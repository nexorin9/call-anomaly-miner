"""叫号序列构建模块"""
from typing import List, Dict, Tuple
from datetime import datetime, timedelta
from .data_model import CallRecord


class CallSequenceBuilder:
    """叫号序列构建器"""

    def __init__(self, records: List[CallRecord]):
        self.records = records
        self._patient_seqs: Dict[str, List[CallRecord]] = {}
        self._doctor_seqs: Dict[str, List[CallRecord]] = {}

    def build_patient_sequences(self) -> Dict[str, List[CallRecord]]:
        """按患者ID聚合叫号记录为序列

        Returns:
            Dict[str, List[CallRecord]]: 患者ID到叫号记录序列的映射
        """
        patient_seqs = {}
        for record in self.records:
            pid = record.patient_id
            if pid not in patient_seqs:
                patient_seqs[pid] = []
            patient_seqs[pid].append(record)

        # 按时间排序
        for pid in patient_seqs:
            patient_seqs[pid].sort(key=lambda r: r.timestamp)

        self._patient_seqs = patient_seqs
        return patient_seqs

    def build_doctor_sequences(self) -> Dict[str, List[CallRecord]]:
        """按医生ID聚合叫号记录为序列

        Returns:
            Dict[str, List[CallRecord]]: 医生ID到叫号记录序列的映射
        """
        doctor_seqs = {}
        for record in self.records:
            did = record.doctor_id
            if did not in doctor_seqs:
                doctor_seqs[did] = []
            doctor_seqs[did].append(record)

        # 按时间排序
        for did in doctor_seqs:
            doctor_seqs[did].sort(key=lambda r: r.timestamp)

        self._doctor_seqs = doctor_seqs
        return doctor_seqs

    def sliding_window(self, sequences: Dict[str, List[CallRecord]],
                      window_size: timedelta) -> Dict[str, List[Tuple[str, List[CallRecord]]]]:
        """按时间窗口切分序列

        Args:
            sequences: 患者或医生序列
            window_size: 时间窗口大小

        Returns:
            Dict[str, List[Tuple[window_id, records]]]: 切分后的序列
        """
        windowed = {}

        for entity_id, records in sequences.items():
            if not records:
                continue

            windows = []
            window_start = records[0].timestamp
            window_records = []

            for record in records:
                if record.timestamp - window_start <= window_size:
                    window_records.append(record)
                else:
                    if window_records:
                        window_id = f"{entity_id}_{window_start.strftime('%Y%m%d_%H%M')}"
                        windows.append((window_id, window_records))

                    # start new window
                    window_start = record.timestamp
                    window_records = [record]

            # last window
            if window_records:
                window_id = f"{entity_id}_{window_start.strftime('%Y%m%d_%H%M')}"
                windows.append((window_id, window_records))

            windowed[entity_id] = windows

        return windowed

    def get_sequence_stats(self) -> dict:
        """获取序列统计信息"""
        stats = {
            'patient_count': len(self._patient_seqs),
            'doctor_count': len(self._doctor_seqs),
        }

        if self._patient_seqs:
            patient_lengths = [len(v) for v in self._patient_seqs.values()]
            stats['patient_seq_lengths'] = {
                'min': min(patient_lengths),
                'max': max(patient_lengths),
                'avg': sum(patient_lengths) / len(patient_lengths)
            }

        if self._doctor_seqs:
            doctor_lengths = [len(v) for v in self._doctor_seqs.values()]
            stats['doctor_seq_lengths'] = {
                'min': min(doctor_lengths),
                'max': max(doctor_lengths),
                'avg': sum(doctor_lengths) / len(doctor_lengths)
            }

        return stats

    def sequences_to_itemsets(self, sequences: Dict[str, List[CallRecord]]) -> List[List[str]]:
        """将序列转换为项集列表（用于PrefixSpan）

        Args:
            sequences: 患者或医生序列 dict

        Returns:
            List[List[str]]: 项集列表，每项是一个事件序列
        """
        itemsets = []
        for entity_id, records in sequences.items():
            # 将每条记录转换为可哈希的字符串表示
            items = []
            for r in records:
                item = f"{r.status}:{r.room}:{r.call_count}"
                items.append(item)
            itemsets.append(items)

        return itemsets


def sequences_to_itemsets(sequences: Dict[str, List[CallRecord]]) -> List[List[str]]:
    """将序列转换为项集列表（用于PrefixSpan）

    Args:
        sequences: 患者或医生序列 dict

    Returns:
        List[List[str]]: 项集列表，每项是一个事件序列
    """
    itemsets = []
    for entity_id, records in sequences.items():
        # 将每条记录转换为可哈希的字符串表示
        items = []
        for r in records:
            item = f"{r.status}:{r.room}:{r.call_count}"
            items.append(item)
        itemsets.append(items)

    return itemsets