"""导出器 - 支持CSV和JSON格式导出异常清单和分析结果"""
import csv
import json
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime
from .anomaly_detector import AnomalyRecord, AnomalyScorer


def export_anomalies(anomalies: List[AnomalyRecord],
                     output_path: str,
                     include_evidence: bool = False) -> str:
    """导出异常清单为CSV

    Args:
        anomalies: 异常记录列表
        output_path: 输出CSV文件路径
        include_evidence: 是否包含证据详情（JSON格式）

    Returns:
        实际保存的文件路径
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = ['anomaly_type', 'severity', 'score', 'patient_id',
                  'doctor_id', 'room', 'description']

    if include_evidence:
        fieldnames.append('evidence')

    with open(output, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for a in anomalies:
            row = {
                'anomaly_type': a.anomaly_type.value,
                'severity': a.severity.value,
                'score': round(a.score, 2),
                'patient_id': a.patient_id or '',
                'doctor_id': a.doctor_id or '',
                'room': a.room or '',
                'description': a.description
            }

            if include_evidence:
                row['evidence'] = json.dumps(a.evidence, ensure_ascii=False)

            writer.writerow(row)

    return str(output.absolute())


def export_summary(report: Dict,
                   output_path: str,
                   data_source: str = "",
                   params: Optional[Dict] = None) -> str:
    """导出摘要统计为CSV

    Args:
        report: score_aggregation()返回的摘要字典
        output_path: 输出CSV文件路径
        data_source: 数据来源说明
        params: 分析参数

    Returns:
        实际保存的文件路径
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    with open(output, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)

        # 标题
        writer.writerow(['叫号异常检测摘要'])
        writer.writerow(['生成时间', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])

        if data_source:
            writer.writerow(['数据来源', data_source])

        if params:
            writer.writerow([])
            writer.writerow(['分析参数'])
            for key, value in params.items():
                writer.writerow([key, value])

        writer.writerow([])
        writer.writerow(['统计指标'])
        writer.writerow(['总异常数', report.get('total_anomalies', 0)])
        writer.writerow(['高危数', report.get('high_count', 0)])
        writer.writerow(['中危数', report.get('medium_count', 0)])
        writer.writerow(['低危数', report.get('low_count', 0)])
        writer.writerow(['平均评分', f"{report.get('avg_score', 0):.1f}"])
        writer.writerow(['最高评分', f"{report.get('max_score', 0):.1f}"])

        writer.writerow([])
        writer.writerow(['按类型统计'])
        for anom_type, items in report.get('by_type', {}).items():
            writer.writerow([anom_type, len(items)])

    return str(output.absolute())


def export_json(anomalies: List[AnomalyRecord],
                report: Dict,
                output_path: str,
                data_source: str = "",
                params: Optional[Dict] = None,
                include_raw_data: bool = False) -> str:
    """导出完整分析结果为JSON格式

    Args:
        anomalies: 异常记录列表
        report: score_aggregation()返回的摘要字典
        output_path: 输出JSON文件路径
        data_source: 数据来源说明
        params: 分析参数
        include_raw_data: 是否包含原始异常数据（用于完全复现）

    Returns:
        实际保存的文件路径
    """
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    result = {
        'meta': {
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'data_source': data_source,
            'version': '1.0.0'
        },
        'parameters': params or {},
        'summary': {
            'total_anomalies': report.get('total_anomalies', 0),
            'high_count': report.get('high_count', 0),
            'medium_count': report.get('medium_count', 0),
            'low_count': report.get('low_count', 0),
            'avg_score': report.get('avg_score', 0.0),
            'max_score': report.get('max_score', 0.0)
        },
        'anomalies': [a.to_dict() for a in anomalies]
    }

    with open(output, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    return str(output.absolute())


def export_anomalies_from_scorer(scorer: AnomalyScorer,
                                  output_dir: str,
                                  data_source: str = "",
                                  params: Optional[Dict] = None) -> Dict[str, str]:
    """从AnomalyScorer导出所有CSV

    Args:
        scorer: 异常检测器
        output_dir: 输出目录
        data_source: 数据来源
        params: 分析参数

    Returns:
        包含导出文件路径的字典
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    anomalies = scorer._anomalies if scorer._anomalies else scorer.detect_all()
    report = scorer.score_aggregation()

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    results = {}

    # 导出异常清单
    anomaly_file = output_path / f"anomalies_{timestamp}.csv"
    results['anomalies'] = export_anomalies(anomalies, str(anomaly_file))

    # 导出摘要
    summary_file = output_path / f"summary_{timestamp}.csv"
    results['summary'] = export_summary(report, str(summary_file), data_source, params)

    return results


def demo():
    """演示导出功能"""
    from datetime import datetime, timedelta
    from .data_model import CallRecord

    # 构造模拟数据
    now = datetime.now()
    records = [
        CallRecord(timestamp=now, patient_id="P001", doctor_id="D001",
                   room="R1", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=10), patient_id="P002",
                   doctor_id="D001", room="R1", status="no_show", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=15), patient_id="P002",
                   doctor_id="D001", room="R1", status="no_show", call_count=2),
    ]

    # 添加更多记录模拟医生积压
    for i in range(25):
        records.append(
            CallRecord(
                timestamp=now + timedelta(hours=2, minutes=i),
                patient_id=f"P{i + 100}",
                doctor_id="D002",
                room="R2",
                status="arrived",
                call_count=1
            )
        )

    # 运行检测
    scorer = AnomalyScorer(records)
    anomalies = scorer.detect_all()
    report = scorer.score_aggregation()

    # 导出JSON
    json_path = export_json(
        anomalies, report,
        output_path="../data/result.json",
        data_source="模拟数据",
        params={'min_support': 0.1, 'time_window': 60}
    )

    print(f"JSON结果已导出: {json_path}")

    # 导出CSV
    results = export_anomalies_from_scorer(
        scorer,
        output_dir="../data",
        data_source="模拟数据",
        params={'min_support': 0.1, 'time_window': 60}
    )

    print(f"异常清单已导出: {results['anomalies']}")
    print(f"摘要已导出: {results['summary']}")


if __name__ == "__main__":
    demo()