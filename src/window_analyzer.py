"""医生窗口负载分析器"""
from typing import List, Dict, Tuple, Optional
from collections import defaultdict
from .data_model import CallRecord


class WindowAnalyzer:
    """医生窗口负载分析器

    按医生统计叫号量、等待时长、超时率，辅助发现积压窗口
    """

    def __init__(self, records: List[CallRecord]):
        """初始化

        Args:
            records: 叫号记录列表
        """
        self.records = records
        self._doctor_index: Dict[str, List[CallRecord]] = defaultdict(list)
        self._build_index()

    def _build_index(self):
        """构建医生索引"""
        for record in self.records:
            self._doctor_index[record.doctor_id].append(record)

    def compute_doctor_load(self) -> Dict[str, Dict[str, int]]:
        """计算医生叫号负载

        Returns:
            医生ID到负载统计的映射
            包含: total_calls, arrived, no_show, repeat_call, cancelled
        """
        result = {}
        for doctor_id, recs in self._doctor_index.items():
            arrived = sum(1 for r in recs if r.status == 'arrived')
            no_show = sum(1 for r in recs if r.status == 'no_show')
            repeat_call = sum(1 for r in recs if r.status == 'repeat_call')
            cancelled = sum(1 for r in recs if r.status == 'cancelled')

            result[doctor_id] = {
                'doctor_id': doctor_id,
                'total_calls': len(recs),
                'arrived': arrived,
                'no_show': no_show,
                'repeat_call': repeat_call,
                'cancelled': cancelled,
                'arrival_rate': arrived / len(recs) if recs else 0.0,
            }
        return result

    def compute_wait_time(self) -> Dict[str, float]:
        """计算平均等待时长（基于相邻到达记录的时间差估算）

        Returns:
            医生ID到平均等待时长的映射（分钟）
            等待时长通过同医生相邻叫号记录的时间差估算
        """
        wait_times = defaultdict(list)

        for doctor_id, recs in self._doctor_index.items():
            # 按时间排序
            sorted_recs = sorted(recs, key=lambda r: r.timestamp)
            arrived_recs = [r for r in sorted_recs if r.status == 'arrived']

            for i in range(1, len(arrived_recs)):
                delta = (arrived_recs[i].timestamp - arrived_recs[i-1].timestamp).total_seconds() / 60.0
                wait_times[doctor_id].append(delta)

        result = {}
        for doctor_id, times in wait_times.items():
            result[doctor_id] = sum(times) / len(times) if times else 0.0
        return result

    def detect_backlog_doctors(self, backlog_threshold: int = 20,
                                wait_threshold: float = 30.0) -> List[Dict]:
        """检测积压医生

        Args:
            backlog_threshold: 叫号量阈值（超过此值认为是积压）
            wait_threshold: 等待时长阈值（分钟，超过此值认为是积压）

        Returns:
            积压医生列表
        """
        loads = self.compute_doctor_load()
        wait_times = self.compute_wait_time()

        backlog_doctors = []
        for doctor_id, load in loads.items():
            is_backlog = False
            reasons = []

            if load['total_calls'] >= backlog_threshold:
                is_backlog = True
                reasons.append(f"叫号量积压({load['total_calls']}次)")

            wait = wait_times.get(doctor_id, 0)
            if wait >= wait_threshold:
                is_backlog = True
                reasons.append(f"平均等待时长异常({wait:.1f}分钟)")

            if is_backlog:
                backlog_doctors.append({
                    'doctor_id': doctor_id,
                    'total_calls': load['total_calls'],
                    'avg_wait_time': wait,
                    'arrival_rate': load['arrival_rate'],
                    'reasons': reasons
                })

        # 按总叫号量降序排列
        backlog_doctors.sort(key=lambda x: x['total_calls'], reverse=True)
        return backlog_doctors

    def get_doctor_summary(self) -> Dict[str, Dict]:
        """获取医生汇总统计

        Returns:
            医生统计字典
        """
        loads = self.compute_doctor_load()
        wait_times = self.compute_wait_time()

        result = {}
        for doctor_id in loads:
            result[doctor_id] = {
                **loads[doctor_id],
                'avg_wait_time': wait_times.get(doctor_id, 0.0)
            }
        return result

    def summary_text(self) -> str:
        """生成分析摘要文本

        Returns:
            可打印的摘要文本
        """
        loads = self.compute_doctor_load()
        wait_times = self.compute_wait_time()

        lines = [
            "=" * 60,
            "医生窗口负载分析",
            "=" * 60,
        ]

        for doctor_id in sorted(loads.keys()):
            load = loads[doctor_id]
            wait = wait_times.get(doctor_id, 0.0)

            lines.append(f"\n医生 {doctor_id}:")
            lines.append(f"  总叫号量: {load['total_calls']}")
            lines.append(f"  已到达: {load['arrived']} ({load['arrival_rate']*100:.1f}%)")
            lines.append(f"  爽约: {load['no_show']}")
            lines.append(f"  重呼: {load['repeat_call']}")
            lines.append(f"  取消: {load['cancelled']}")
            lines.append(f"  平均等待时长: {wait:.1f}分钟")

        backlog = self.detect_backlog_doctors()
        if backlog:
            lines.append(f"\n{'=' * 60}")
            lines.append(f"积压警告: {len(backlog)}位医生")
            for b in backlog:
                lines.append(f"  {b['doctor_id']}: {', '.join(b['reasons'])}")

        lines.append("=" * 60)
        return "\n".join(lines)


def demo():
    """演示分析器"""
    from datetime import datetime, timedelta

    now = datetime.now()
    records = [
        # D001 高负载医生
        CallRecord(timestamp=now, patient_id="P001", doctor_id="D001",
                   room="R1", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=3), patient_id="P002",
                   doctor_id="D001", room="R1", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=6), patient_id="P003",
                   doctor_id="D001", room="R1", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=9), patient_id="P004",
                   doctor_id="D001", room="R1", status="no_show", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=12), patient_id="P005",
                   doctor_id="D001", room="R1", status="arrived", call_count=1),
        # D002 正常负载
        CallRecord(timestamp=now, patient_id="P010", doctor_id="D002",
                   room="R2", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=10), patient_id="P011",
                   doctor_id="D002", room="R2", status="arrived", call_count=1),
    ]

    analyzer = WindowAnalyzer(records)

    print(analyzer.summary_text())
    print()
    print("各医生负载:", analyzer.compute_doctor_load())
    print()
    print("积压医生:", analyzer.detect_backlog_doctors())


if __name__ == "__main__":
    demo()