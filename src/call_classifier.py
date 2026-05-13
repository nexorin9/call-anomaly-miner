"""叫号状态分类器"""
from typing import List, Dict, Tuple
from collections import defaultdict
from .data_model import CallRecord


class CallClassifier:
    """叫号状态分类器

    根据叫号状态（到达/未到/重呼）分类统计，辅助异常检测
    """

    def __init__(self, records: List[CallRecord]):
        """初始化

        Args:
            records: 叫号记录列表
        """
        self.records = records
        self._status_index: Dict[str, List[CallRecord]] = defaultdict(list)
        self._patient_index: Dict[str, List[CallRecord]] = defaultdict(list)
        self._build_indices()

    def _build_indices(self):
        """构建状态和患者索引"""
        for record in self.records:
            self._status_index[record.status].append(record)
            self._patient_index[record.patient_id].append(record)

    def classify_by_status(self) -> Dict[str, List[CallRecord]]:
        """按状态分类叫号记录

        Returns:
            状态到记录列表的映射，键为 status 值
        """
        return dict(self._status_index)

    def compute_no_show_rate(self) -> Dict[str, float]:
        """计算患者爽约率

        Returns:
            患者ID到爽约率的映射（0.0-1.0）
            爽约率 = 患者爽约次数 / 患者总叫号次数
        """
        no_show_rate = {}
        for patient_id, recs in self._patient_index.items():
            total = len(recs)
            no_show_count = sum(1 for r in recs if r.status == 'no_show')
            no_show_rate[patient_id] = no_show_count / total if total > 0 else 0.0
        return no_show_rate

    def compute_repeat_call_rate(self) -> Dict[str, float]:
        """计算重复叫号率

        Returns:
            患者ID到重复叫号率的映射（0.0-1.0）
            重复叫号率 = 重复叫号次数 / 患者总叫号次数
        """
        repeat_call_rate = {}
        for patient_id, recs in self._patient_index.items():
            total = len(recs)
            repeat_count = sum(1 for r in recs if r.status == 'repeat_call')
            repeat_call_rate[patient_id] = repeat_count / total if total > 0 else 0.0
        return repeat_call_rate

    def get_status_summary(self) -> Dict[str, int]:
        """获取各状态记录数统计

        Returns:
            状态到记录数的映射
        """
        return {status: len(recs) for status, recs in self._status_index.items()}

    def get_patient_stats(self, patient_id: str) -> Dict:
        """获取指定患者的统计信息

        Args:
            patient_id: 患者ID

        Returns:
            患者统计信息字典
        """
        recs = self._patient_index.get(patient_id, [])
        if not recs:
            return {}

        statuses = defaultdict(int)
        for r in recs:
            statuses[r.status] += 1

        total = len(recs)
        return {
            'patient_id': patient_id,
            'total_calls': total,
            'arrived': statuses.get('arrived', 0),
            'no_show': statuses.get('no_show', 0),
            'repeat_call': statuses.get('repeat_call', 0),
            'cancelled': statuses.get('cancelled', 0),
            'no_show_rate': statuses.get('no_show', 0) / total if total > 0 else 0.0,
            'repeat_call_rate': statuses.get('repeat_call', 0) / total if total > 0 else 0.0,
        }

    def get_high_risk_patients(self, no_show_threshold: float = 0.5,
                                repeat_threshold: float = 0.5) -> List[Dict]:
        """获取高风险患者（爽约率或重复叫号率超过阈值）

        Args:
            no_show_threshold: 爽约率阈值（默认0.5）
            repeat_threshold: 重复叫号率阈值（默认0.5）

        Returns:
            高风险患者列表
        """
        high_risk = []
        for patient_id in self._patient_index:
            stats = self.get_patient_stats(patient_id)
            if (stats.get('no_show_rate', 0) >= no_show_threshold or
                stats.get('repeat_call_rate', 0) >= repeat_threshold):
                high_risk.append(stats)
        return high_risk

    def summary_text(self) -> str:
        """生成分类摘要文本

        Returns:
            可打印的摘要文本
        """
        status_summary = self.get_status_summary()
        total = len(self.records)

        lines = [
            "=" * 50,
            "叫号状态分类统计",
            "=" * 50,
            f"总记录数: {total}",
        ]

        for status, count in sorted(status_summary.items()):
            pct = (count / total * 100) if total > 0 else 0
            lines.append(f"  {status}: {count} ({pct:.1f}%)")

        no_show_rate = self.compute_no_show_rate()
        high_risk = [pid for pid, rate in no_show_rate.items() if rate >= 0.5]

        if high_risk:
            lines.append(f"\n高风险患者（爽约率>=50%）: {len(high_risk)}人")
            for pid in high_risk[:5]:
                lines.append(f"  {pid}: {no_show_rate[pid]*100:.1f}%")
            if len(high_risk) > 5:
                lines.append(f"  ... 共{len(high_risk)}人")

        lines.append("=" * 50)
        return "\n".join(lines)


def demo():
    """演示分类器"""
    from datetime import datetime, timedelta

    now = datetime.now()
    records = [
        CallRecord(timestamp=now, patient_id="P001", doctor_id="D001",
                   room="R1", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=5), patient_id="P001",
                   doctor_id="D001", room="R1", status="arrived", call_count=2),
        CallRecord(timestamp=now + timedelta(minutes=10), patient_id="P002",
                   doctor_id="D001", room="R1", status="no_show", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=15), patient_id="P002",
                   doctor_id="D001", room="R1", status="no_show", call_count=2),
        CallRecord(timestamp=now + timedelta(minutes=20), patient_id="P002",
                   doctor_id="D001", room="R1", status="repeat_call", call_count=3),
        CallRecord(timestamp=now + timedelta(minutes=25), patient_id="P003",
                   doctor_id="D002", room="R2", status="arrived", call_count=1),
    ]

    classifier = CallClassifier(records)

    print(classifier.summary_text())
    print()
    print("各状态分类:", classifier.classify_by_status())
    print()
    print("爽约率:", classifier.compute_no_show_rate())
    print()
    print("重复叫号率:", classifier.compute_repeat_call_rate())
    print()
    print("高风险患者:", classifier.get_high_risk_patients())


if __name__ == "__main__":
    demo()