"""叫号日志数据模型"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List
import csv
from pathlib import Path


@dataclass
class CallRecord:
    """叫号记录"""
    timestamp: datetime
    patient_id: str
    doctor_id: str
    room: str
    status: str  # arrived, no_show, repeat_call, cancelled
    call_count: int = 1

    def __post_init__(self):
        """数据类型校验"""
        if not self.patient_id:
            raise ValueError("patient_id cannot be empty")
        if not self.doctor_id:
            raise ValueError("doctor_id cannot be empty")

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            'timestamp': self.timestamp.isoformat(),
            'patient_id': self.patient_id,
            'doctor_id': self.doctor_id,
            'room': self.room,
            'status': self.status,
            'call_count': self.call_count
        }


class CSVLoader:
    """CSV文件加载器"""

    def __init__(self, filepath: str):
        self.filepath = Path(filepath)
        self.records: List[CallRecord] = []
        self._loaded = False

    def read_csv(self) -> List[CallRecord]:
        """读取CSV文件"""
        if not self.filepath.exists():
            raise FileNotFoundError(f"File not found: {self.filepath}")

        records = []
        with open(self.filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    record = CallRecord(
                        timestamp=datetime.fromisoformat(row['timestamp']),
                        patient_id=row['patient_id'].strip(),
                        doctor_id=row['doctor_id'].strip(),
                        room=row['room'].strip(),
                        status=row['status'].strip(),
                        call_count=int(row.get('call_count', 1))
                    )
                    records.append(record)
                except (KeyError, ValueError) as e:
                    raise ValueError(f"Invalid row format: {row}, error: {e}")

        self.records = records
        self._loaded = True
        return records

    def validate(self) -> bool:
        """验证数据完整性"""
        if not self._loaded:
            self.read_csv()

        # 检查必填字段
        required_fields = ['timestamp', 'patient_id', 'doctor_id', 'room', 'status']
        for i, record in enumerate(self.records):
            if not record.patient_id:
                raise ValueError(f"Row {i}: missing patient_id")
            if not record.doctor_id:
                raise ValueError(f"Row {i}: missing doctor_id")

        return True

    def filter_by_timerange(self, start: Optional[datetime] = None,
                           end: Optional[datetime] = None) -> List[CallRecord]:
        """按时间范围筛选"""
        if not self._loaded:
            self.read_csv()

        filtered = self.records
        if start:
            filtered = [r for r in filtered if r.timestamp >= start]
        if end:
            filtered = [r for r in filtered if r.timestamp <= end]

        return filtered

    def get_summary(self) -> dict:
        """获取数据摘要"""
        if not self._loaded:
            self.read_csv()

        statuses = {}
        for r in self.records:
            statuses[r.status] = statuses.get(r.status, 0) + 1

        return {
            'total_records': len(self.records),
            'status_counts': statuses,
            'time_range': {
                'start': min(r.timestamp for r in self.records).isoformat(),
                'end': max(r.timestamp for r in self.records).isoformat()
            } if self.records else None
        }