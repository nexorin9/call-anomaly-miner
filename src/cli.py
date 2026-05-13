"""CLI工具主入口"""
import click
import sys
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, List, Dict

from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.panel import Panel
from rich import box
from rich.syntax import Syntax

from .data_model import CSVLoader
from .sequence_builder import CallSequenceBuilder, sequences_to_itemsets
from .prefixspan import PrefixSpan
from .anomaly_detector import AnomalyScorer, SeverityLevel
from .exporter import export_anomalies, export_summary, export_json as json_exporter
from .logger import setup_logger

console = Console()


@click.command()
@click.option('--input', '-i', 'input_path', required=True, type=click.Path(exists=True),
              help='输入CSV文件路径')
@click.option('--output', '-o', 'output_path', type=click.Path(),
              help='输出HTML报告路径（可选）')
@click.option('--min-support', '-s', type=float, default=0.1,
              help='最小支持度阈值 (0-1)，默认 0.1')
@click.option('--time-window', '-w', type=int, default=60,
              help='时间窗口大小（分钟），默认 60')
@click.option('--no-show-threshold', type=int, default=2,
              help='反复叫号不到次数阈值，默认 2')
@click.option('--backlog-threshold', type=int, default=20,
              help='医生积压阈值，默认 20')
@click.option('--repeat-call-threshold', type=int, default=3,
              help='高频重呼阈值，默认 3')
@click.option('--wait-time-threshold', type=int, default=30,
              help='等待时长阈值（分钟），默认 30')
@click.option('--preview', '-p', is_flag=True,
              help='预览模式：显示数据样本')
@click.option('--verbose', '-v', is_flag=True,
              help='详细日志模式')
@click.option('--export-csv', '-e', type=click.Path(),
              help='导出异常清单为CSV文件路径')
@click.option('--export-json', '-j', type=click.Path(),
              help='导出完整分析结果为JSON文件路径')
@click.option('--log-level', '-l', type=click.Choice(['DEBUG', 'INFO', 'WARNING', 'ERROR']),
              default='INFO', help='日志级别，默认 INFO')
@click.option('--log-dir', type=click.Path(),
              help='日志文件目录（可选，默认输出到控制台）')
def main(input_path: str, output_path: Optional[str], min_support: float,
         time_window: int, no_show_threshold: int, backlog_threshold: int,
         repeat_call_threshold: int, wait_time_threshold: int,
         preview: bool, verbose: bool, export_csv: Optional[str],
         export_json: Optional[str], log_level: str, log_dir: Optional[str]):
    """叫号异常模式挖掘工具

    从HIS叫号日志中挖掘可疑行为模式，帮助护士长和门诊办公室快速发现叫号系统中的异常情况。
    """
    # 初始化日志
    logger = setup_logger(log_level=log_level, log_dir=log_dir)
    logger.info(f"开始分析: {input_path}")

    if verbose:
        console.print(f"[dim]开始分析: {input_path}[/dim]")
        console.print(f"[dim]最小支持度: {min_support}, 时间窗口: {time_window}分钟[/dim]")
        console.print(f"[dim]日志级别: {log_level}[/dim]")

    # 1. 加载数据
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]加载数据...", total=None)

        try:
            loader = CSVLoader(input_path)
            records = loader.read_csv()
            loader.validate()

            logger.info("数据加载完成")
            if verbose:
                console.print(f"[green]✓[/green] 成功加载 {len(records)} 条记录")

            summary = loader.get_summary()
        except Exception as e:
            logger.error(f"数据加载失败: {e}")
            console.print(f"[red]✗ 数据加载失败: {e}[/red]")
            sys.exit(1)
        finally:
            progress.update(task, completed=True)

    # 预览模式
    if preview:
        show_preview(loader, summary)
        return

    # 2. 构建序列
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]构建叫号序列...", total=None)

        builder = CallSequenceBuilder(records)
        patient_seqs = builder.build_patient_sequences()
        doctor_seqs = builder.build_doctor_sequences()
        logger.info(f"序列构建完成: {len(patient_seqs)} 患者序列, {len(doctor_seqs)} 医生序列")

        if verbose:
            stats = builder.get_sequence_stats()
            console.print(f"[green]✓[/green] 患者序列: {stats['patient_count']}, 医生序列: {stats['doctor_count']}")

        progress.update(task, completed=True)

    # 3. 模式挖掘
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]挖掘频繁模式...", total=None)

        # 构建项集
        patient_itemsets = sequences_to_itemsets(patient_seqs)

        # PrefixSpan挖掘
        prefixspan = PrefixSpan(min_support=min_support, max_pattern_length=5)
        patterns = prefixspan.fit(patient_itemsets)
        logger.info(f"模式挖掘完成: 挖掘出 {len(patterns)} 个频繁模式")

        if verbose:
            console.print(f"[green]✓[/green] 挖掘出 {len(patterns)} 个频繁模式")

        progress.update(task, completed=True)

    # 4. 异常检测
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]检测异常模式...", total=None)

        scorer = AnomalyScorer(
            records,
            no_show_threshold=no_show_threshold,
            backlog_threshold=backlog_threshold,
            repeat_call_threshold=repeat_call_threshold,
            wait_time_threshold=wait_time_threshold
        )
        anomalies = scorer.detect_all()
        report = scorer.score_aggregation()
        logger.info(f"异常检测完成: 检测到 {report['total_anomalies']} 个异常 (高危:{report['high_count']}, 中危:{report['medium_count']}, 低危:{report['low_count']})")

        progress.update(task, completed=True)

    # 5. 显示结果
    analysis_params = {
        'min_support': min_support,
        'time_window': time_window,
        'no_show_threshold': no_show_threshold,
        'backlog_threshold': backlog_threshold
    }
    show_anomaly_report(scorer, report, verbose, export_csv, anomalies, input_path, analysis_params, json_output=export_json)

    # 6. 生成HTML报告（如果指定了输出路径）
    if output_path:
        from .report_generator import ReportGenerator
        from pathlib import Path
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            TimeElapsedColumn(),
            console=console
        ) as progress:
            task = progress.add_task("[cyan]生成HTML报告...", total=None)

            try:
                template_dir = Path(__file__).parent.parent / "templates"
                gen = ReportGenerator(template_dir=str(template_dir))

                html = gen.render_html(
                    anomalies=anomalies,
                    summary=report,
                    data_source=input_path
                )

                output_path_abs = gen.save_report(html, output_path)
                logger.info(f"HTML报告已生成: {output_path_abs}")
                console.print(f"[green]✓[/green] 报告已生成: {output_path_abs}")
            except Exception as e:
                logger.error(f"报告生成失败: {e}")
                console.print(f"[red]✗ 报告生成失败: {e}[/red]")
            finally:
                progress.update(task, completed=True)


def show_preview(loader: CSVLoader, summary: dict):
    """显示数据预览"""
    console.print(Panel.fit(
        "[bold cyan]数据预览模式[/bold cyan]",
        border_style="cyan"
    ))

    # 摘要信息
    table = Table(box=box.ROUNDED)
    table.add_column("指标", style="cyan")
    table.add_column("值", style="white")

    table.add_row("总记录数", str(summary['total_records']))
    table.add_row("时间范围", f"{summary['time_range']['start']} ~ {summary['time_range']['end']}")

    for status, count in summary['status_counts'].items():
        table.add_row(f"状态: {status}", str(count))

    console.print(table)

    # 前10条记录
    console.print("\n[cyan]前10条记录:[/cyan]")
    record_table = Table(box=box.SIMPLE)
    record_table.add_column("时间", style="dim")
    record_table.add_column("患者ID")
    record_table.add_column("医生ID")
    record_table.add_column("诊室")
    record_table.add_column("状态")
    record_table.add_column("叫号次数")

    for r in loader.records[:10]:
        record_table.add_row(
            r.timestamp.strftime('%H:%M:%S'),
            r.patient_id,
            r.doctor_id,
            r.room,
            r.status,
            str(r.call_count)
        )

    console.print(record_table)


def show_anomaly_report(scorer: AnomalyScorer, report: dict, verbose: bool = False,
                        export_csv: Optional[str] = None, anomalies: List = None,
                        data_source: str = "", analysis_params: Dict = None,
                        json_output: Optional[str] = None):
    """显示异常检测报告"""
    console.print(Panel.fit(
        "[bold red]叫号异常检测报告[/bold red]",
        border_style="red"
    ))

    # 统计摘要
    summary_table = Table(box=box.ROUNDED, show_header=False)
    summary_table.add_column("指标", style="cyan", width=20)
    summary_table.add_column("值", style="white", width=20)

    summary_table.add_row("总异常数", str(report['total_anomalies']))

    high_count = report['high_count']
    medium_count = report['medium_count']
    low_count = report['low_count']

    summary_table.add_row("高危", f"[red]{high_count}[/red]")
    summary_table.add_row("中危", f"[yellow]{medium_count}[/yellow]")
    summary_table.add_row("低危", f"[green]{low_count}[/green]")

    summary_table.add_row("平均评分", f"{report['avg_score']:.1f}")
    summary_table.add_row("最高评分", f"{report['max_score']:.1f}")

    console.print(summary_table)

    # TOP异常清单 - 按级别分组显示
    if report['total_anomalies'] > 0:
        # 按级别分组
        grouped = scorer.group_by_severity()

        severity_labels_display = {
            SeverityLevel.HIGH: "高危",
            SeverityLevel.MEDIUM: "中危",
            SeverityLevel.LOW: "低危"
        }

        severity_colors = {
            SeverityLevel.HIGH: "red",
            SeverityLevel.MEDIUM: "yellow",
            SeverityLevel.LOW: "green"
        }

        for level in [SeverityLevel.HIGH, SeverityLevel.MEDIUM, SeverityLevel.LOW]:
            items = grouped.get(level, [])
            if not items:
                continue

            label = severity_labels_display[level]
            color = severity_colors.get(level, "white")
            count = len(items)

            console.print(f"\n[bold][{color}]{label}[/{color}][/bold] ({count}条)")

            anomaly_table = Table(box=box.SIMPLE)
            anomaly_table.add_column("类型", width=15)
            anomaly_table.add_column("评分", width=8, justify="right")
            anomaly_table.add_column("描述", width=45)

            for a in items[:10]:  # 每组最多显示10条
                anomaly_table.add_row(
                    a.anomaly_type.value,
                    f"[{color}]{a.score:.0f}[/{color}]",
                    a.description
                )

            console.print(anomaly_table)

            if count > 10:
                console.print(f"[dim]... 还有 {count - 10} 条未显示[/dim]")

        if verbose:
            # 按类型详细统计
            console.print("\n[cyan]按类型统计:[/cyan]")
            for anom_type, items in report['by_type'].items():
                console.print(f"  {anom_type}: {len(items)} 条")
    else:
        console.print("\n[green]✓ 未检测到异常[/green]")

    # CSV导出
    if export_csv:
        try:
            csv_path = export_anomalies(anomalies, export_csv)
            console.print(f"\n[green]✓[/green] 异常清单已导出: {csv_path}")

            # 同时导出摘要
            from pathlib import Path
            summary_path = Path(export_csv).parent / f"summary_{Path(export_csv).stem}.csv"
            summary_path_str = export_summary(report, str(summary_path), data_source, analysis_params or {})
            console.print(f"[green]✓[/green] 摘要已导出: {summary_path_str}")
        except Exception as e:
            console.print(f"[red]✗ CSV导出失败: {e}[/red]")

    # JSON导出
    if json_output:
        try:
            json_path = json_exporter(anomalies, report, json_output,
                                    data_source, analysis_params)
            console.print(f"\n[green]✓[/green] JSON结果已导出: {json_path}")
        except Exception as e:
            console.print(f"[red]✗ JSON导出失败: {e}[/red]")


if __name__ == "__main__":
    main()