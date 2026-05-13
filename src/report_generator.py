"""HTML报告生成器"""
from typing import Dict, List, Optional
from datetime import datetime
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from .anomaly_detector import AnomalyScorer, AnomalyRecord, SeverityLevel


class ReportGenerator:
    """HTML报告生成器"""

    def __init__(self, template_dir: str = "templates"):
        """初始化

        Args:
            template_dir: 模板目录路径
        """
        self.template_dir = Path(template_dir)
        self.env = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )

        # 注册自定义过滤器
        self.env.filters['default'] = self._default_filter

    def _default_filter(self, value, default_value=""):
        """处理None值的默认过滤器"""
        return value if value is not None else default_value

    def render_html(self, anomalies: List[AnomalyRecord],
                   summary: Dict, data_source: str = "未知",
                   records: Optional[List] = None) -> str:
        """使用Jinja2渲染HTML

        Args:
            anomalies: 异常记录列表
            summary: 摘要统计
            data_source: 数据来源
            records: 原始叫号记录列表（用于生成热力图）

        Returns:
            渲染后的HTML字符串
        """
        template = self.env.get_template('report.html')

        # 生成报告时间
        report_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # 处理异常数据
        anomaly_list = [a.to_dict() for a in anomalies]

        # 生成图表数据
        charts_data = self.generate_charts(anomalies, summary)

        # 生成热力图数据（如果提供了原始记录）
        # 热力图显示所有医生的叫号分布，所以传空列表让函数自己收集所有医生
        heatmap_data = None
        if records:
            heatmap_data = self.generate_heatmap_data(records, [])

        html = template.render(
            report_time=report_time,
            data_source=data_source,
            summary=summary,
            anomalies=anomaly_list,
            type_distribution=charts_data['type_distribution'],
            severity_labels=charts_data['severity_labels'],
            severity_data=charts_data['severity_data'],
            doctor_labels=charts_data['doctor_labels'],
            doctor_data=charts_data['doctor_data'],
            heatmap_data=heatmap_data
        )

        return html

    def generate_summary(self, scorer: AnomalyScorer) -> Dict:
        """生成异常摘要统计

        Args:
            scorer: 异常检测器

        Returns:
            摘要统计字典
        """
        report = scorer.score_aggregation()
        return report

    def generate_heatmap_data(self, records: List, doctor_labels: List[str]) -> Dict:
        """生成热力图数据

        Args:
            records: 原始叫号记录列表
            doctor_labels: 医生ID列表

        Returns:
            热力图数据字典，包含 hour_labels, doctor_labels, heatmap_data
        """
        from collections import defaultdict
        from datetime import datetime

        # 按小时和医生统计叫号量
        hour_doctor_count: Dict[Tuple[int, str], int] = defaultdict(int)

        for record in records:
            hour = record.timestamp.hour
            hour_doctor_count[(hour, record.doctor_id)] += 1

        # 生成医生标签
        all_doctors = sorted(set(r.doctor_id for r in records))
        if not doctor_labels:
            doctor_labels = all_doctors

        # 小时范围 8:00-18:00（医院常见门诊时间）
        hour_labels = [f"{h:02d}:00" for h in range(8, 19)]

        # 构建热力图数据矩阵
        heatmap_data = []
        max_val = 1
        for h in range(8, 19):
            for doctor_id in doctor_labels:
                count = hour_doctor_count.get((h, doctor_id), 0)
                heatmap_data.append([doctor_labels.index(doctor_id), h - 8, count])
                if count > max_val:
                    max_val = count

        return {
            'hour_labels': hour_labels,
            'doctor_labels': doctor_labels,
            'heatmap_data': heatmap_data,
            'max_val': max_val
        }

    def generate_charts(self, anomalies: List[AnomalyRecord],
                       summary: Dict) -> Dict:
        """生成ECharts图表数据

        Args:
            anomalies: 异常记录列表
            summary: 摘要统计

        Returns:
            图表数据字典
        """
        # 异常类型分布
        type_counts: Dict[str, int] = {}
        for anomaly in anomalies:
            t = anomaly.anomaly_type.value if hasattr(anomaly.anomaly_type, 'value') else str(anomaly.anomaly_type)
            type_counts[t] = type_counts.get(t, 0) + 1

        type_distribution = [
            {'name': k, 'value': v} for k, v in type_counts.items()
        ]

        # 严重级别分布
        severity_labels = ['高危', '中危', '低危']
        severity_data = [
            summary.get('high_count', 0),
            summary.get('medium_count', 0),
            summary.get('low_count', 0)
        ]

        # 医生统计（从异常记录中提取）
        doctor_counts: Dict[str, int] = {}
        for anomaly in anomalies:
            if anomaly.doctor_id:
                doctor_counts[anomaly.doctor_id] = doctor_counts.get(anomaly.doctor_id, 0) + 1

        doctor_labels = list(doctor_counts.keys())
        doctor_data = list(doctor_counts.values())

        return {
            'type_distribution': type_distribution,
            'severity_labels': severity_labels,
            'severity_data': severity_data,
            'doctor_labels': doctor_labels,
            'doctor_data': doctor_data
        }

    def save_report(self, html: str, output_path: str) -> str:
        """保存HTML报告

        Args:
            html: HTML内容
            output_path: 输出路径

        Returns:
            实际保存的文件路径
        """
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        with open(output, 'w', encoding='utf-8') as f:
            f.write(html)

        return str(output.absolute())


def demo():
    """演示报告生成"""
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
        CallRecord(timestamp=now + timedelta(minutes=20), patient_id="P002",
                   doctor_id="D001", room="R1", status="arrived", call_count=3),
    ]

    # 运行异常检测
    scorer = AnomalyScorer(records)
    anomalies = scorer.detect_all()
    summary = scorer.score_aggregation()

    # 生成报告
    generator = ReportGenerator(template_dir='../templates')
    html = generator.render_html(anomalies, summary, data_source="模拟数据")

    # 保存报告
    output_path = generator.save_report(html, '../data/demo_report.html')
    print(f"报告已生成: {output_path}")


if __name__ == "__main__":
    demo()
