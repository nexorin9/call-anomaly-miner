"""异常检测与评分引擎"""
from typing import List, Dict, Tuple, Optional
from enum import Enum
from collections import defaultdict
from datetime import datetime, timedelta
from .data_model import CallRecord


class SeverityLevel(Enum):
    """异常严重级别"""
    HIGH = "高危"
    MEDIUM = "中危"
    LOW = "低危"


class AnomalyType(Enum):
    """异常类型"""
    NO_SHOW = "反复叫号不到"
    LONG_WAIT = "等待时长异常"
    DOCTOR_BACKLOG = "医生窗口积压"
    REPEAT_CALL = "高频重呼"


class AnomalyRecord:
    """异常记录"""

    def __init__(self, anomaly_type: AnomalyType, severity: SeverityLevel,
                 score: float, patient_id: Optional[str] = None,
                 doctor_id: Optional[str] = None, room: Optional[str] = None,
                 description: str = "", evidence: Dict = None):
        self.anomaly_type = anomaly_type
        self.severity = severity
        self.score = score
        self.patient_id = patient_id
        self.doctor_id = doctor_id
        self.room = room
        self.description = description
        self.evidence = evidence or {}

    def to_dict(self) -> dict:
        return {
            'anomaly_type': self.anomaly_type.value,
            'severity': self.severity.value,
            'score': round(self.score, 2),
            'patient_id': self.patient_id,
            'doctor_id': self.doctor_id,
            'room': self.room,
            'description': self.description,
            'evidence': self.evidence
        }


class AnomalyScorer:
    """异常检测与评分引擎"""

    def __init__(self, records: List[CallRecord],
                 no_show_threshold: int = 2,
                 backlog_threshold: int = 20,
                 repeat_call_threshold: int = 3,
                 wait_time_threshold: int = 30,
                 severity_high: int = 60,
                 severity_medium: int = 30,
                 severity_low: int = 0):
        """初始化

        Args:
            records: 叫号记录列表
            no_show_threshold: 反复叫号不到次数阈值（超过此值判定为异常）
            backlog_threshold: 医生积压阈值（单日叫号量超过此值判定为积压）
            repeat_call_threshold: 高频重呼阈值（同一患者重呼次数超过此值判定为异常）
            wait_time_threshold: 等待时长阈值（分钟，超过此值判定为等待异常）
            severity_high: 高危阈值（评分>=此值判定为高危）
            severity_medium: 中危阈值（评分>=此值判定为中危）
            severity_low: 低危阈值（评分>=此值判定为低危）
        """
        self.records = records
        self.no_show_threshold = no_show_threshold
        self.backlog_threshold = backlog_threshold
        self.repeat_call_threshold = repeat_call_threshold
        self.wait_time_threshold = wait_time_threshold
        self.severity_high = severity_high
        self.severity_medium = severity_medium
        self.severity_low = severity_low
        self._anomalies: List[AnomalyRecord] = []

    def compute_anomaly_score(self, anomaly_type: AnomalyType,
                              base_count: int, threshold: int) -> float:
        """基于模式出现频率计算异常分

        Args:
            anomaly_type: 异常类型
            base_count: 实际出现次数/量
            threshold: 阈值

        Returns:
            异常评分 (0-100)
        """
        if base_count <= threshold:
            return 0.0

        # 超出比例越大，分数越高
        ratio = base_count / threshold
        if ratio >= 3:
            return 100.0
        elif ratio >= 2:
            return 75.0
        elif ratio >= 1.5:
            return 50.0
        else:
            return 25.0 + (ratio - 1.0) * 50

    def detect_no_show_patterns(self) -> List[AnomalyRecord]:
        """检测反复叫号不到模式

        查找同一患者 no_show 次数超过阈值的记录

        Returns:
            异常记录列表
        """
        patient_no_shows: Dict[str, List[CallRecord]] = defaultdict(list)

        for record in self.records:
            if record.status == 'no_show':
                patient_no_shows[record.patient_id].append(record)

        anomalies = []
        for patient_id, no_show_records in patient_no_shows.items():
            count = len(no_show_records)
            if count >= self.no_show_threshold:
                score = self.compute_anomaly_score(
                    AnomalyType.NO_SHOW, count, self.no_show_threshold
                )
                severity = self._score_to_severity(score)
                room = no_show_records[0].room if no_show_records else None
                anomaly = AnomalyRecord(
                    anomaly_type=AnomalyType.NO_SHOW,
                    severity=severity,
                    score=score,
                    patient_id=patient_id,
                    room=room,
                    description=f"患者 {patient_id} 反复叫号不到 {count} 次",
                    evidence={
                        'no_show_count': count,
                        'records': [r.to_dict() for r in no_show_records]
                    }
                )
                anomalies.append(anomaly)

        return anomalies

    def detect_long_wait_patterns(self) -> List[AnomalyRecord]:
        """检测等待时长异常模式

        查找患者从挂号到最后叫号之间等待时间过长的记录

        Returns:
            异常记录列表
        """
        # 按患者分组，按时间排序
        patient_records: Dict[str, List[CallRecord]] = defaultdict(list)
        for record in self.records:
            patient_records[record.patient_id].append(record)

        for pid in patient_records:
            patient_records[pid].sort(key=lambda r: r.timestamp)

        anomalies = []
        for patient_id, recs in patient_records.items():
            if len(recs) < 2:
                continue

            # 计算相邻到达事件之间的时间差
            for i in range(1, len(recs)):
                prev = recs[i - 1]
                curr = recs[i]

                if prev.status == 'no_show' and curr.status == 'arrived':
                    wait_minutes = (curr.timestamp - prev.timestamp).total_seconds() / 60
                    if wait_minutes >= self.wait_time_threshold:
                        score = self.compute_anomaly_score(
                            AnomalyType.LONG_WAIT,
                            int(wait_minutes),
                            self.wait_time_threshold
                        )
                        severity = self._score_to_severity(score)
                        anomaly = AnomalyRecord(
                            anomaly_type=AnomalyType.LONG_WAIT,
                            severity=severity,
                            score=score,
                            patient_id=patient_id,
                            room=curr.room,
                            doctor_id=curr.doctor_id,
                            description=f"患者 {patient_id} 等待 {wait_minutes:.0f} 分钟（阈值 {self.wait_time_threshold} 分钟）",
                            evidence={
                                'wait_minutes': wait_minutes,
                                'threshold': self.wait_time_threshold,
                                'no_show_record': prev.to_dict(),
                                'arrived_record': curr.to_dict()
                            }
                        )
                        anomalies.append(anomaly)

        return anomalies

    def detect_doctor_backlog_patterns(self) -> List[AnomalyRecord]:
        """检测医生窗口积压模式

        统计每个医生每天的叫号量，超过阈值判定为积压

        Returns:
            异常记录列表
        """
        # 按医生+日期统计叫号量
        doctor_daily: Dict[Tuple[str, str], int] = defaultdict(int)
        doctor_records: Dict[Tuple[str, str], List[CallRecord]] = defaultdict(list)

        for record in self.records:
            date_key = record.timestamp.strftime('%Y-%m-%d')
            key = (record.doctor_id, date_key)
            doctor_daily[key] += 1
            doctor_records[key].append(record)

        anomalies = []
        for (doctor_id, date), count in doctor_daily.items():
            if count >= self.backlog_threshold:
                score = self.compute_anomaly_score(
                    AnomalyType.DOCTOR_BACKLOG,
                    count,
                    self.backlog_threshold
                )
                severity = self._score_to_severity(score)
                recs = doctor_records[(doctor_id, date)]
                rooms = list(set(r.room for r in recs))
                anomaly = AnomalyRecord(
                    anomaly_type=AnomalyType.DOCTOR_BACKLOG,
                    severity=severity,
                    score=score,
                    doctor_id=doctor_id,
                    room=', '.join(rooms),
                    description=f"医生 {doctor_id} 在 {date} 叫号 {count} 次（阈值 {self.backlog_threshold}）",
                    evidence={
                        'date': date,
                        'call_count': count,
                        'threshold': self.backlog_threshold,
                        'rooms': rooms,
                        'records': [r.to_dict() for r in recs]
                    }
                )
                anomalies.append(anomaly)

        return anomalies

    def detect_repeat_call_patterns(self) -> List[AnomalyRecord]:
        """检测高频重呼模式

        查找同一患者在短时间间隔内被重复叫号的记录

        Returns:
            异常记录列表
        """
        patient_records: Dict[str, List[CallRecord]] = defaultdict(list)
        for record in self.records:
            patient_records[record.patient_id].append(record)

        for pid in patient_records:
            patient_records[pid].sort(key=lambda r: r.timestamp)

        anomalies = []
        for patient_id, recs in patient_records.items():
            repeat_count = 0
            repeat_records = []
            for i in range(1, len(recs)):
                prev = recs[i - 1]
                curr = recs[i]
                if prev.patient_id == curr.patient_id and prev.status == 'repeat_call':
                    repeat_count += 1
                    repeat_records.append(curr)

            if repeat_count >= self.repeat_call_threshold:
                score = self.compute_anomaly_score(
                    AnomalyType.REPEAT_CALL,
                    repeat_count,
                    self.repeat_call_threshold
                )
                severity = self._score_to_severity(score)
                room = recs[0].room if recs else None
                anomaly = AnomalyRecord(
                    anomaly_type=AnomalyType.REPEAT_CALL,
                    severity=severity,
                    score=score,
                    patient_id=patient_id,
                    room=room,
                    description=f"患者 {patient_id} 高频重呼 {repeat_count + 1} 次",
                    evidence={
                        'repeat_count': repeat_count + 1,
                        'threshold': self.repeat_call_threshold,
                        'records': [r.to_dict() for r in repeat_records]
                    }
                )
                anomalies.append(anomaly)

        return anomalies

    def detect_all(self) -> List[AnomalyRecord]:
        """执行所有异常检测

        Returns:
            所有检测到的异常列表
        """
        anomalies = []
        anomalies.extend(self.detect_no_show_patterns())
        anomalies.extend(self.detect_long_wait_patterns())
        anomalies.extend(self.detect_doctor_backlog_patterns())
        anomalies.extend(self.detect_repeat_call_patterns())

        self._anomalies = anomalies
        return anomalies

    def score_aggregation(self, anomalies: List[AnomalyRecord] = None) -> Dict:
        """多模式综合评分

        Args:
            anomalies: 异常列表，如果为None则使用detect_all的结果

        Returns:
            综合评分报告
        """
        if anomalies is None:
            anomalies = self._anomalies if self._anomalies else self.detect_all()

        if not anomalies:
            return {
                'total_anomalies': 0,
                'high_count': 0,
                'medium_count': 0,
                'low_count': 0,
                'avg_score': 0.0,
                'max_score': 0.0,
                'by_type': {}
            }

        high = [a for a in anomalies if a.severity == SeverityLevel.HIGH]
        medium = [a for a in anomalies if a.severity == SeverityLevel.MEDIUM]
        low = [a for a in anomalies if a.severity == SeverityLevel.LOW]

        scores = [a.score for a in anomalies]

        # 按类型分组
        by_type: Dict[str, List] = defaultdict(list)
        for a in anomalies:
            by_type[a.anomaly_type.value].append(a.to_dict())

        return {
            'total_anomalies': len(anomalies),
            'high_count': len(high),
            'medium_count': len(medium),
            'low_count': len(low),
            'avg_score': sum(scores) / len(scores),
            'max_score': max(scores),
            'by_type': dict(by_type)
        }

    def get_top_anomalies(self, n: int = 20,
                          min_severity: SeverityLevel = SeverityLevel.LOW) -> List[AnomalyRecord]:
        """获取评分最高的N个异常

        Args:
            n: 返回数量
            min_severity: 最低严重级别

        Returns:
            排序后的异常列表
        """
        if not self._anomalies:
            self.detect_all()

        severity_order = {
            SeverityLevel.HIGH: 0,
            SeverityLevel.MEDIUM: 1,
            SeverityLevel.LOW: 2
        }

        filtered = [a for a in self._anomalies
                    if severity_order[a.severity] <= severity_order[min_severity]]

        filtered.sort(key=lambda a: (-a.score, severity_order[a.severity]))

        return filtered[:n]

    def sort_by_severity(self, anomalies: List[AnomalyRecord] = None) -> List[AnomalyRecord]:
        """按严重级别排序异常清单

        排序规则：高危在前，同级别按评分降序

        Args:
            anomalies: 异常列表，如果为None则使用内部列表

        Returns:
            排序后的异常列表
        """
        if anomalies is None:
            anomalies = self._anomalies if self._anomalies else self.detect_all()

        severity_order = {
            SeverityLevel.HIGH: 0,
            SeverityLevel.MEDIUM: 1,
            SeverityLevel.LOW: 2
        }

        return sorted(
            anomalies,
            key=lambda a: (severity_order.get(a.severity, 99), -a.score)
        )

    def group_by_severity(self, anomalies: List[AnomalyRecord] = None) -> Dict[SeverityLevel, List[AnomalyRecord]]:
        """按严重级别分组异常

        Args:
            anomalies: 异常列表，如果为None则使用内部列表

        Returns:
            按级别分组的异常字典
        """
        if anomalies is None:
            anomalies = self._anomalies if self._anomalies else self.detect_all()

        groups: Dict[SeverityLevel, List[AnomalyRecord]] = {
            SeverityLevel.HIGH: [],
            SeverityLevel.MEDIUM: [],
            SeverityLevel.LOW: []
        }

        for a in anomalies:
            groups[a.severity].append(a)

        # 每个组内按评分降序
        for level in groups:
            groups[level].sort(key=lambda x: -x.score)

        return groups

    def _score_to_severity(self, score: float) -> SeverityLevel:
        """将评分转换为严重级别

        Args:
            score: 异常评分 (0-100)

        Returns:
            严重级别
        """
        if score >= self.severity_high:
            return SeverityLevel.HIGH
        elif score >= self.severity_medium:
            return SeverityLevel.MEDIUM
        else:
            return SeverityLevel.LOW

    def summary_text(self) -> str:
        """生成异常摘要文本

        Returns:
            可打印的摘要文本
        """
        if not self._anomalies:
            self.detect_all()

        report = self.score_aggregation()

        lines = [
            "=" * 60,
            "叫号异常检测报告",
            "=" * 60,
            f"总异常数: {report['total_anomalies']}",
            f"  高危: {report['high_count']}",
            f"  中危: {report['medium_count']}",
            f"  低危: {report['low_count']}",
            f"平均评分: {report['avg_score']:.1f}",
            f"最高评分: {report['max_score']:.1f}",
            "-" * 60,
            "TOP 异常清单:",
            "-" * 60
        ]

        top = self.get_top_anomalies(10)
        for i, a in enumerate(top, 1):
            lines.append(
                f"{i}. [{a.severity.value}] {a.anomaly_type.value} | "
                f"评分:{a.score:.0f} | {a.description}"
            )

        lines.append("=" * 60)
        return "\n".join(lines)


def demo():
    """演示异常检测"""
    from datetime import datetime, timedelta

    # 构造模拟数据
    now = datetime.now()
    records = [
        # 正常记录
        CallRecord(timestamp=now, patient_id="P001", doctor_id="D001",
                   room="R1", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=5), patient_id="P002",
                   doctor_id="D001", room="R1", status="arrived", call_count=1),
        # 反复叫号不到
        CallRecord(timestamp=now + timedelta(minutes=10), patient_id="P003",
                   doctor_id="D001", room="R1", status="no_show", call_count=1),
        CallRecord(timestamp=now + timedelta(minutes=15), patient_id="P003",
                   doctor_id="D001", room="R1", status="no_show", call_count=2),
        CallRecord(timestamp=now + timedelta(minutes=20), patient_id="P003",
                   doctor_id="D001", room="R1", status="no_show", call_count=3),
        # 医生积压
        CallRecord(timestamp=now + timedelta(hours=1), patient_id="P010",
                   doctor_id="D002", room="R2", status="arrived", call_count=1),
        CallRecord(timestamp=now + timedelta(hours=1, minutes=1), patient_id="P011",
                   doctor_id="D002", room="R2", status="arrived", call_count=1),
    ]

    # 添加更多记录模拟积压
    for i in range(25):
        records.append(
            CallRecord(
                timestamp=now + timedelta(hours=2, minutes=i),
                patient_id=f"P{i + 100}",
                doctor_id="D003",
                room="R3",
                status="arrived",
                call_count=1
            )
        )

    # 运行检测
    scorer = AnomalyScorer(records)
    anomalies = scorer.detect_all()
    report = scorer.score_aggregation()

    print(scorer.summary_text())


if __name__ == "__main__":
    demo()