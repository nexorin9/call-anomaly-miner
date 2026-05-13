"""叫号异常模式挖掘工具 - 主程序入口"""
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List
import argparse

import yaml

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.data_model import CSVLoader
from src.sequence_builder import CallSequenceBuilder
from src.prefixspan import PrefixSpan
from src.anomaly_detector import AnomalyScorer
from src.report_generator import ReportGenerator
from src.cli import console


def load_config(config_path: str) -> Dict[str, Any]:
    """加载YAML配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        配置字典
    """
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        return config or {}
    except Exception as e:
        console.print(f"[red]✗ 配置文件加载失败: {e}[/red]")
        sys.exit(1)


def get_config_value(config: Dict[str, Any], key_path: str, default: Any = None) -> Any:
    """从配置字典中获取值，支持嵌套key路径

    Args:
        config: 配置字典
        key_path: key路径，用点分隔，如 'analysis.min_support'
        default: 默认值

    Returns:
        配置值
    """
    keys = key_path.split('.')
    value = config
    for key in keys:
        if isinstance(value, dict):
            value = value.get(key)
        else:
            return default
        if value is None:
            return default
    return value


def run_analysis(input_file: str,
                output_file: Optional[str] = None,
                min_support: float = 0.1,
                time_window: Optional[int] = None,
                verbose: bool = False,
                config: Optional[Dict[str, Any]] = None):
    """主函数：数据加载→序列构建→模式挖掘→异常检测→报告生成

    Args:
        input_file: 输入CSV文件路径
        output_file: 输出HTML报告路径（可选）
        min_support: 最小支持度阈值
        time_window: 时间窗口大小（分钟）
        verbose: 是否显示详细日志
        config: 配置字典（可选）
    """
    start_time = datetime.now()

    # 从配置中获取参数（CLI参数优先）
    if config:
        max_pattern_length = get_config_value(config, 'analysis.max_pattern_length', 5)
        no_show_threshold = get_config_value(config, 'anomaly_detection.no_show_threshold', 0.5)
        report_title = get_config_value(config, 'output.report_title', '叫号异常模式挖掘报告')
    else:
        max_pattern_length = 5
        no_show_threshold = 0.5
        report_title = '叫号异常模式挖掘报告'

    # 1. 数据加载
    if verbose:
        console.print(f"[cyan]加载数据: {input_file}[/cyan]")

    try:
        loader = CSVLoader(input_file)
        records = loader.read_csv()
        loader.validate()

        if verbose:
            summary = loader.get_summary()
            console.print(f"[green]✓[/green] 加载 {len(records)} 条记录")
            console.print(f"  时间范围: {summary['time_range']['start']} ~ {summary['time_range']['end']}")

        # 时间范围筛选
        if time_window:
            end_time = datetime.now()
            start_time_filter = end_time.replace(hour=0, minute=0, second=0)
            records = loader.filter_by_timerange(start=start_time_filter, end=end_time)
            if verbose:
                console.print(f"[green]✓[/green] 时间窗口筛选后: {len(records)} 条记录")

    except Exception as e:
        console.print(f"[red]✗ 数据加载失败: {e}[/red]")
        sys.exit(1)

    # 2. 序列构建
    if verbose:
        console.print(f"[cyan]构建叫号序列...[/cyan]")

    try:
        builder = CallSequenceBuilder(records)
        patient_sequences = builder.build_patient_sequences()
        doctor_sequences = builder.build_doctor_sequences()

        if verbose:
            console.print(f"[green]✓[/green] 构建 {len(patient_sequences)} 个患者序列")
            console.print(f"[green]✓[/green] 构建 {len(doctor_sequences)} 个医生序列")

        # 转换为项集格式用于模式挖掘
        patient_itemsets = builder.sequences_to_itemsets(patient_sequences)
        doctor_itemsets = builder.sequences_to_itemsets(doctor_sequences)

    except Exception as e:
        console.print(f"[red]✗ 序列构建失败: {e}[/red]")
        sys.exit(1)

    # 3. 模式挖掘
    if verbose:
        console.print(f"[cyan]挖掘频繁模式 (min_support={min_support})...[/cyan]")

    try:
        prefixspan = PrefixSpan(min_support=min_support, max_pattern_length=max_pattern_length)
        all_sequences = patient_itemsets + doctor_itemsets
        patterns = prefixspan.fit(all_sequences)

        if verbose:
            console.print(f"[green]✓[/green] 挖掘出 {len(patterns)} 个频繁模式")
            top_patterns = prefixspan.get_top_patterns(5)
            if top_patterns:
                console.print("\n[yellow]TOP 5 频繁模式:[/yellow]")
                for i, (pattern, count) in enumerate(top_patterns, 1):
                    console.print(f"  {i}. {' → '.join(pattern)} ({count}次)")

    except Exception as e:
        console.print(f"[red]✗ 模式挖掘失败: {e}[/red]")
        sys.exit(1)

    # 4. 异常检测
    if verbose:
        console.print(f"[cyan]执行异常检测...[/cyan]")

    try:
        # 获取异常检测配置
        if config:
            no_show_threshold = get_config_value(config, 'anomaly_detection.no_show_threshold', 0.5)
            repeat_call_threshold = get_config_value(config, 'anomaly_detection.repeat_call_threshold', 0.5)
            backlog_threshold = get_config_value(config, 'anomaly_detection.backlog_threshold', 20)
            severity_high = get_config_value(config, 'severity_thresholds.high', 60)
            severity_medium = get_config_value(config, 'severity_thresholds.medium', 30)
            severity_low = get_config_value(config, 'severity_thresholds.low', 0)
        else:
            no_show_threshold = 0.5
            repeat_call_threshold = 0.5
            backlog_threshold = 20
            severity_high = 60
            severity_medium = 30
            severity_low = 0

        scorer = AnomalyScorer(records,
                               no_show_threshold=no_show_threshold,
                               repeat_call_threshold=repeat_call_threshold,
                               backlog_threshold=backlog_threshold,
                               wait_time_threshold=30,
                               severity_high=severity_high,
                               severity_medium=severity_medium,
                               severity_low=severity_low)
        anomalies = scorer.detect_all()
        summary = scorer.score_aggregation()

        if verbose:
            console.print(f"[green]✓[/green] 检测到 {summary['total_anomalies']} 个异常")
            console.print(f"  高危: {summary['high_count']}, 中危: {summary['medium_count']}, 低危: {summary['low_count']}")

        # 打印摘要
        console.print("\n" + scorer.summary_text())

    except Exception as e:
        console.print(f"[red]✗ 异常检测失败: {e}[/red]")
        sys.exit(1)

    # 5. 报告生成
    if output_file:
        if verbose:
            console.print(f"[cyan]生成HTML报告: {output_file}[/cyan]")

        try:
            # 确定模板目录
            template_dir = Path(__file__).parent.parent / "templates"
            generator = ReportGenerator(template_dir=str(template_dir))

            html = generator.render_html(
                anomalies=anomalies,
                summary=summary,
                data_source=input_file,
                records=records
            )

            output_path = generator.save_report(html, output_file)

            if verbose:
                console.print(f"[green]✓[/green] 报告已保存: {output_path}")

        except Exception as e:
            console.print(f"[red]✗ 报告生成失败: {e}[/red]")
            sys.exit(1)

    # 统计耗时
    elapsed = (datetime.now() - start_time).total_seconds()
    if verbose:
        console.print(f"\n[dim]总耗时: {elapsed:.2f}秒[/dim]")

    # 返回结果供批量处理使用
    return {
        'records': records,
        'anomalies': anomalies,
        'summary': summary,
        'patterns': patterns if 'patterns' in dir() else []
    }


def batch_process(input_files: List[str],
                 output_dir: Optional[str] = None,
                 min_support: float = 0.1,
                 time_window: Optional[int] = None,
                 verbose: bool = False,
                 config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """批量处理多个CSV文件

    Args:
        input_files: 输入CSV文件路径列表
        output_dir: 输出目录（可选，用于存放汇总报告）
        min_support: 最小支持度阈值
        time_window: 时间窗口大小（分钟）
        verbose: 是否显示详细日志
        config: 配置字典（可选）

    Returns:
        包含处理结果统计的字典
    """
    from src.report_generator import ReportGenerator

    results = {}
    all_anomalies = []
    total_records = 0
    total_anomalies = 0

    for input_file in input_files:
        if verbose:
            console.print(f"\n[cyan]处理文件: {input_file}[/cyan]")

        try:
            # 执行单文件分析
            file_results = run_analysis(
                input_file=input_file,
                output_file=None,  # 不生成单文件HTML报告
                min_support=min_support,
                time_window=time_window,
                verbose=verbose,
                config=config
            )

            results[input_file] = {
                'status': 'success',
                'records': len(file_results.get('records', [])),
                'anomalies': len(file_results.get('anomalies', []))
            }

            all_anomalies.extend(file_results.get('anomalies', []))
            total_records += len(file_results.get('records', []))
            total_anomalies += len(file_results.get('anomalies', []))

        except Exception as e:
            results[input_file] = {
                'status': 'error',
                'error': str(e)
            }
            if verbose:
                console.print(f"[red]✗ 文件处理失败: {e}[/red]")

    # 生成汇总报告（如果指定了输出目录）
    if output_dir and all_anomalies:
        if verbose:
            console.print(f"\n[cyan]生成汇总报告: {output_dir}[/cyan]")

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # 统计汇总
        summary = {
            'total_files': len(input_files),
            'successful': sum(1 for r in results.values() if r['status'] == 'success'),
            'failed': sum(1 for r in results.values() if r['status'] == 'error'),
            'total_records': total_records,
            'total_anomalies': total_anomalies
        }

        # 生成HTML汇总报告
        template_dir = Path(__file__).parent.parent / "templates"
        generator = ReportGenerator(template_dir=str(template_dir))

        report_html = generator.render_html(
            anomalies=all_anomalies[:100],  # 限制最多100条异常
            summary={
                'total_anomalies': total_anomalies,
                'high_count': sum(1 for a in all_anomalies if a.severity.value == '高危'),
                'medium_count': sum(1 for a in all_anomalies if a.severity.value == '中危'),
                'low_count': sum(1 for a in all_anomalies if a.severity.value == '低危'),
                'avg_score': sum(a.score for a in all_anomalies) / len(all_anomalies) if all_anomalies else 0,
                'max_score': max(a.score for a in all_anomalies) if all_anomalies else 0
            },
            data_source=f"批量处理 {len(input_files)} 个文件",
            records=[]
        )

        summary_file = output_path / f"batch_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        generator.save_report(report_html, str(summary_file))

        if verbose:
            console.print(f"[green]✓[/green] 汇总报告已保存: {summary_file}")

        return {'summary': summary, 'details': results, 'summary_file': str(summary_file)}

    return {'summary': {
        'total_files': len(input_files),
        'successful': sum(1 for r in results.values() if r['status'] == 'success'),
        'failed': sum(1 for r in results.values() if r['status'] == 'error'),
        'total_records': total_records,
        'total_anomalies': total_anomalies
    }, 'details': results}


def main():
    """CLI入口"""
    parser = argparse.ArgumentParser(
        description="叫号异常模式挖掘工具 - 从HIS叫号日志中挖掘可疑行为模式",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m src.main --input data/call_log.csv --output report.html --verbose
  python -m src.main --input data/call_log.csv --min-support 0.05
  python -m src.main --input data/call_log.csv --time-window 120
  python -m src.main --batch file1.csv file2.csv file3.csv --output-dir reports/
        """
    )

    parser.add_argument(
        '--input', '-i',
        help='输入CSV文件路径'
    )

    parser.add_argument(
        '--output', '-o',
        help='输出HTML报告路径（可选）'
    )

    parser.add_argument(
        '--min-support', '-s',
        type=float,
        default=0.1,
        help='最小支持度阈值 (0-1，默认0.1)'
    )

    parser.add_argument(
        '--time-window', '-w',
        type=int,
        help='时间窗口大小（分钟，可选）'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='显示详细日志'
    )

    parser.add_argument(
        '--preview', '-p',
        action='store_true',
        help='预览数据样本（前10条）'
    )

    parser.add_argument(
        '--config', '-c',
        help='YAML配置文件路径（可选）'
    )

    parser.add_argument(
        '--batch',
        nargs='+',
        help='批量处理多个CSV文件路径'
    )

    parser.add_argument(
        '--output-dir',
        help='批量处理时输出汇总报告的目录'
    )

    args = parser.parse_args()

    # 校验必须提供 --input 或 --batch
    if not args.input and not args.batch:
        parser.error('必须提供 --input 或 --batch 参数')

    # 加载配置文件
    config = None
    if args.config:
        config = load_config(args.config)
        if args.verbose:
            console.print(f"[cyan]已加载配置文件: {args.config}[/cyan]")

    # 批量处理模式
    if args.batch:
        try:
            batch_results = batch_process(
                input_files=args.batch,
                output_dir=args.output_dir,
                min_support=args.min_support,
                time_window=args.time_window,
                verbose=args.verbose,
                config=config
            )
            console.print(f"\n[green]✓[/green] 批量处理完成")
            console.print(f"  总文件数: {batch_results['summary']['total_files']}")
            console.print(f"  成功: {batch_results['summary']['successful']}, 失败: {batch_results['summary']['failed']}")
            console.print(f"  总记录数: {batch_results['summary']['total_records']}")
            console.print(f"  总异常数: {batch_results['summary']['total_anomalies']}")
            return
        except Exception as e:
            console.print(f"[red]✗ 批量处理失败: {e}[/red]")
            sys.exit(1)

    # 预览模式
    if args.preview:
        try:
            loader = CSVLoader(args.input)
            records = loader.read_csv()
            console.print("[cyan]数据预览（前10条）:[/cyan]")
            for i, record in enumerate(records[:10], 1):
                console.print(f"  {i}. {record}")
            return
        except Exception as e:
            console.print(f"[red]✗ 数据预览失败: {e}[/red]")
            sys.exit(1)

    # 执行主流程
    run_analysis(
        input_file=args.input,
        output_file=args.output,
        min_support=args.min_support,
        time_window=args.time_window,
        verbose=args.verbose,
        config=config
    )


if __name__ == "__main__":
    main()
