"""PrefixSpan序列挖掘算法实现"""
from typing import List, Dict, Set, Tuple, Optional
from collections import defaultdict
import re
import time


class PrefixSpan:
    """PrefixSpan序列挖掘算法

    用于从叫号序列中挖掘频繁模式，识别异常行为。
    """

    def __init__(self, min_support: float = 0.1, max_pattern_length: int = 5,
                 max_runtime: float = 30.0, enable_sampling: bool = False,
                 sample_rate: float = 0.5):
        """初始化

        Args:
            min_support: 最小支持度阈值 (0-1)
            max_pattern_length: 最大模式长度
            max_runtime: 最大运行时间（秒），超时则停止
            enable_sampling: 是否启用采样处理大数据集
            sample_rate: 采样比例 (0-1)
        """
        self.min_support = min_support
        self.max_pattern_length = max_pattern_length
        self.max_runtime = max_runtime
        self.enable_sampling = enable_sampling
        self.sample_rate = sample_rate
        self.frequent_patterns: List[Tuple[List[str], int]] = []
        self._pattern_counter: Dict[Tuple, int] = defaultdict(int)
        self._start_time: Optional[float] = None
        self._prune_count: int = 0

    def fit(self, sequences: List[List[str]]) -> List[Tuple[List[str], int]]:
        """从序列数据中挖掘频繁模式

        Args:
            sequences: 项集列表，每项是一个事件序列

        Returns:
            List[Tuple[List[str], int]]: 频繁模式列表，每项为 (模式, 出现次数)
        """
        self.frequent_patterns = []
        self._pattern_counter = defaultdict(int)
        self._prune_count = 0

        if not sequences:
            return []

        # 采样处理大数据集
        processed_sequences = sequences
        if self.enable_sampling and len(sequences) > 100:
            import random
            random.seed(42)
            sample_size = int(len(sequences) * self.sample_rate)
            processed_sequences = random.sample(sequences, sample_size)

        # 记录开始时间
        self._start_time = time.time()

        # 计算总序列数
        n_sequences = len(processed_sequences)

        # 初始化：找出所有单项频繁模式
        item_counts: Dict[str, int] = defaultdict(int)
        for seq in processed_sequences:
            seen = set()
            for item in seq:
                if item not in seen:
                    item_counts[item] += 1
                    seen.add(item)

        # 过滤低频项
        min_count = int(self.min_support * n_sequences)
        frequent_items = [(item, count) for item, count in item_counts.items()
                          if count >= min_count]

        # 对每个频繁单项创建前缀投影数据库
        for item, count in sorted(frequent_items, key=lambda x: -x[1]):
            # 检查运行时限制
            if self._is_timeout():
                break

            pattern = [item]
            self.frequent_patterns.append((pattern, count))
            self._pattern_counter[tuple(pattern)] = count

            # 构建投影数据库
            projected_db = self._project_database(processed_sequences, pattern)

            # 递归挖掘更长的模式
            self._prefix_search(projected_db, pattern, min_count)

        # 按支持度排序
        self.frequent_patterns.sort(key=lambda x: -x[1])
        return self.frequent_patterns

    def _project_database(self, sequences: List[List[str]],
                         prefix: List[str]) -> List[List[str]]:
        """构建前缀的投影数据库

        Args:
            sequences: 序列数据库
            prefix: 前缀模式

        Returns:
            投影后的序列数据库
        """
        projected = []
        prefix_len = len(prefix)

        for seq in sequences:
            # 在序列中查找前缀出现的位置
            for i in range(len(seq) - prefix_len + 1):
                # 检查是否匹配前缀
                match = True
                for j in range(prefix_len):
                    if seq[i + j] != prefix[j]:
                        match = False
                        break

                if match:
                    # 提取前缀之后的部分（投影）
                    projected_seq = seq[i + prefix_len:]
                    if projected_seq:
                        projected.append(projected_seq)
                    break  # 只取第一个匹配

        return projected

    def _is_timeout(self) -> bool:
        """检查是否超时"""
        if self._start_time is None:
            return False
        return time.time() - self._start_time > self.max_runtime

    def _prefix_search(self, projected_db: List[List[str]],
                       prefix: List[str], min_count: int):
        """递归前缀搜索

        Args:
            projected_db: 投影数据库
            prefix: 当前前缀
            min_count: 最小支持次数
        """
        # 运行时检查
        if self._is_timeout():
            return

        if len(prefix) >= self.max_pattern_length:
            return

        # 前缀剪枝：如果投影数据库为空，提前终止
        if not projected_db:
            self._prune_count += 1
            return

        # 统计投影数据库中各元素的出现频率
        item_counts: Dict[str, int] = defaultdict(int)

        for seq in projected_db:
            seen = set()
            for item in seq:
                if item not in seen:
                    item_counts[item] += 1
                    seen.add(item)

        # 找出新的频繁项
        frequent_items = [(item, count) for item, count in item_counts.items()
                          if count >= min_count]

        for item, count in sorted(frequent_items, key=lambda x: -x[1]):
            # 运行时检查
            if self._is_timeout():
                return

            new_pattern = prefix + [item]

            # 避免重复模式
            if tuple(new_pattern) in self._pattern_counter:
                continue

            self.frequent_patterns.append((new_pattern, count))
            self._pattern_counter[tuple(new_pattern)] = count

            # 递归挖掘
            new_projected_db = self._project_database(projected_db, new_pattern)

            # 剪枝：空投影不继续递归
            if not new_projected_db:
                self._prune_count += 1
                continue

            self._prefix_search(new_projected_db, new_pattern, min_count)

    def mine_frequent_patterns(self, sequences: List[List[str]]) -> List[Tuple[List[str], int]]:
        """挖掘频繁模式的别名方法"""
        return self.fit(sequences)

    def get_patterns_by_length(self, length: int) -> List[Tuple[List[str], int]]:
        """获取指定长度的模式

        Args:
            length: 模式长度

        Returns:
            指定长度的频繁模式列表
        """
        return [(p, c) for p, c in self.frequent_patterns if len(p) == length]

    def get_top_patterns(self, n: int = 10) -> List[Tuple[List[str], int]]:
        """获取支持度最高的N个模式

        Args:
            n: 返回数量

        Returns:
            支持度最高的模式列表
        """
        return self.frequent_patterns[:n]

    def pattern_to_string(self, pattern: List[str]) -> str:
        """将模式转换为可读字符串

        Args:
            pattern: 模式列表

        Returns:
            可读字符串
        """
        return " -> ".join(pattern)

    def visualize_patterns(self, top_n: int = 20) -> str:
        """生成模式可视化文本

        Args:
            top_n: 显示前N个模式

        Returns:
            可视化文本
        """
        lines = ["=" * 60]
        lines.append("频繁叫号模式挖掘结果")
        lines.append("=" * 60)
        lines.append(f"最小支持度: {self.min_support}")
        lines.append(f"挖掘出的模式总数: {len(self.frequent_patterns)}")
        lines.append("-" * 60)
        lines.append(f"{'模式':<40} {'支持度':>10}")
        lines.append("-" * 60)

        for pattern, count in self.frequent_patterns[:top_n]:
            pattern_str = self.pattern_to_string(pattern)
            lines.append(f"{pattern_str:<40} {count:>10}")

        if len(self.frequent_patterns) > top_n:
            lines.append(f"... 还有 {len(self.frequent_patterns) - top_n} 个模式")

        lines.append("=" * 60)
        return "\n".join(lines)

    def find_rare_patterns(self, sequences: List[List[str]],
                          min_occurrences: int = 2) -> List[Tuple[List[str], int]]:
        """找出低频模式（可能为异常）

        Args:
            sequences: 序列数据库
            min_occurrences: 低频阈值

        Returns:
            低频但非零星的模式
        """
        all_patterns: Dict[Tuple, int] = defaultdict(int)

        for seq in sequences:
            # 枚举所有子序列
            seq_len = len(seq)
            for start in range(seq_len):
                for end in range(start + 1, min(start + self.max_pattern_length + 1, seq_len + 1)):
                    subseq = tuple(seq[start:end])
                    all_patterns[subseq] += 1

        n_sequences = len(sequences)
        threshold = int(min_occurrences * n_sequences)

        # 返回低频模式
        rare = [(list(p), c) for p, c in all_patterns.items()
                if c <= threshold and c > 1]
        rare.sort(key=lambda x: x[1])

        return rare


def demo():
    """演示PrefixSpan算法"""
    # 模拟叫号序列数据
    sequences = [
        ["arrived:R1:1", "arrived:R2:1", "no_show:R1:2"],
        ["arrived:R1:1", "arrived:R2:1", "arrived:R3:1"],
        ["no_show:R1:1", "no_show:R1:2", "no_show:R1:3"],
        ["arrived:R1:1", "arrived:R1:2", "repeat_call:R2:1"],
        ["arrived:R2:1", "arrived:R3:1", "arrived:R1:1"],
        ["no_show:R1:1", "repeat_call:R1:2", "arrived:R1:3"],
        ["arrived:R1:1", "arrived:R2:1", "arrived:R1:2"],
        ["no_show:R1:1", "no_show:R1:2", "arrived:R1:3"],
        ["arrived:R3:1", "arrived:R3:2", "repeat_call:R1:1"],
        ["arrived:R1:1", "arrived:R1:2", "arrived:R1:3"],
    ]

    print("输入序列:")
    for i, seq in enumerate(sequences):
        print(f"  {i + 1}: {seq}")

    # 挖掘频繁模式
    prefixspan = PrefixSpan(min_support=0.2, max_pattern_length=3)
    patterns = prefixspan.fit(sequences)

    print("\n" + prefixspan.visualize_patterns())

    # 查找低频模式
    print("\n低频模式（可能为异常）:")
    rare = prefixspan.find_rare_patterns(sequences, min_occurrences=0.2)
    for pattern, count in rare[:10]:
        print(f"  {' -> '.join(pattern)}: {count}")


if __name__ == "__main__":
    demo()