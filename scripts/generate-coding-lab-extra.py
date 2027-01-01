"""Generate the 80 additional coding-lab problems.

The reference implementation for each problem computes the expected values for
the test inputs, so every curated test case is internally consistent. Running
this script updates:

- the generated block inside ``apps/web/app/codingLabProblems.ts``;
- ``scripts/coding-lab-extra-enrichment.json`` (hints, approach, complexity,
  tags, constraints, edge cases and typed signature for each new problem).

Afterwards run ``node scripts/sync-coding-lab-catalog.mjs`` to rebuild the
backend catalog and frontend fallback details.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict, deque
from heapq import heappop, heappush
from math import gcd
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROBLEMS_TS = ROOT / "apps" / "web" / "app" / "codingLabProblems.ts"
EXTRA_ENRICHMENT = ROOT / "scripts" / "coding-lab-extra-enrichment.json"
EXTRA_BLOCK_START = "// >>> generated extra problems (scripts/generate-coding-lab-extra.py)"
EXTRA_BLOCK_END = "// <<< generated extra problems"

TOPIC_ORDER = [
    "Arrays", "Strings", "Hash maps", "Stacks", "Linked lists",
    "Trees", "Binary search", "Graphs", "Greedy", "Dynamic programming",
]

TOPIC_TAGS = {
    "Arrays": "Array",
    "Strings": "String",
    "Hash maps": "Hash table",
    "Stacks": "Stack",
    "Linked lists": "Linked list",
    "Trees": "Binary tree",
    "Binary search": "Binary search",
    "Graphs": "Graph",
    "Greedy": "Greedy",
    "Dynamic programming": "Dynamic programming",
}

TOPIC_EDGE_CASES = {
    "Arrays": ["Empty array", "Single element", "Negative numbers", "Duplicate values"],
    "Strings": ["Empty string", "Single character", "Repeated characters", "Whitespace-only input"],
    "Hash maps": ["Empty input", "All values distinct", "Repeated values", "Negative numbers or zero"],
    "Stacks": ["Empty input", "Single element", "Nested or interleaved patterns", "Inputs that fully cancel"],
    "Linked lists": ["Empty list", "Single node", "Even and odd lengths", "Operations at the head and tail"],
    "Trees": ["Empty tree", "Single node", "Skewed trees", "Nodes with one missing child"],
    "Binary search": ["Target below the first value", "Target above the last value", "Single element", "Duplicate values where relevant"],
    "Graphs": ["Disconnected graphs", "Isolated nodes", "Cycles", "Empty or single-cell grids"],
    "Greedy": ["Empty input where allowed", "Single element", "Ties in ordering", "Boundary values"],
    "Dynamic programming": ["Empty or zero-size input", "Base cases (0 or 1)", "Unreachable states", "Negative values"],
}


def p(title, topic, difficulty, fn, params, prompt, hints, approach, time, space, tests, ref, tags=None):
    return {
        "title": title, "topic": topic, "difficulty": difficulty,
        "function_name": fn, "parameters": params, "prompt": prompt,
        "hints": hints, "approach": approach, "time": time, "space": space,
        "tests_args": tests, "ref": ref, "tags": tags or [],
    }


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


# Reference implementations (short, direct, only used to compute expected test values).

# --- Arrays ---
def _remove_element(nums, val):
    return sum(1 for x in nums if x != val)


def _merge_sorted(first, second):
    return sorted([*first, *second])


def _plus_one(digits):
    out = digits[:]
    i = len(out) - 1
    while i >= 0 and out[i] == 9:
        out[i] = 0
        i -= 1
    if i < 0:
        return [1, *out]
    out[i] += 1
    return out


def _summary_ranges(nums):
    out = []
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}->{nums[j]}")
        i = j + 1
    return out


def _rotate_matrix(matrix):
    n = len(matrix)
    return [[matrix[n - 1 - c][r] for c in range(n)] for r in range(n)]


def _set_zeroes(matrix):
    rows = {i for i, row in enumerate(matrix) if 0 in row}
    cols = {j for row in matrix for j, v in enumerate(row) if v == 0}
    return [[0 if i in rows or j in cols else v for j, v in enumerate(row)] for i, row in enumerate(matrix)]


def _first_missing_positive(nums):
    seen = set(nums)
    value = 1
    while value in seen:
        value += 1
    return value


def _trap_rain_water(heights):
    left, right = 0, len(heights) - 1
    left_max = right_max = total = 0
    while left < right:
        if heights[left] < heights[right]:
            left_max = max(left_max, heights[left])
            total += left_max - heights[left]
            left += 1
        else:
            right_max = max(right_max, heights[right])
            total += right_max - heights[right]
            right -= 1
    return total


# --- Strings ---
def _last_word_length(text):
    words = text.split()
    return len(words[-1]) if words else 0


def _str_str(haystack, needle):
    return haystack.find(needle)


def _roman_to_int(text):
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    for i, ch in enumerate(text):
        v = values[ch]
        if i + 1 < len(text) and values[text[i + 1]] > v:
            total -= v
        else:
            total += v
    return total


def _longest_palindromic_substring(text):
    best = ""
    for i in range(len(text)):
        for j in range(i + 1, len(text) + 1):
            if j - i > len(best) and text[i:j] == text[i:j][::-1]:
                best = text[i:j]
    return best


def _zigzag_convert(text, rows):
    if rows <= 1 or rows >= len(text):
        return text
    buckets = [""] * rows
    row, step = 0, 1
    for ch in text:
        buckets[row] += ch
        if row == 0:
            step = 1
        elif row == rows - 1:
            step = -1
        row += step
    return "".join(buckets)


def _string_to_integer(text):
    s = text.lstrip()
    if not s:
        return 0
    sign = 1
    if s[0] in "+-":
        sign = -1 if s[0] == "-" else 1
        s = s[1:]
    digits = []
    for ch in s:
        if not ch.isdigit():
            break
        digits.append(ch)
    value = int("".join(digits)) if digits else 0
    value *= sign
    return max(-2147483648, min(2147483647, value))


def _minimum_window_substring(text, target):
    need = Counter(target)
    missing = len(target)
    left = best_start = 0
    best_len = float("inf")
    for right, ch in enumerate(text):
        if need[ch] > 0:
            missing -= 1
        need[ch] -= 1
        while missing == 0:
            if right - left + 1 < best_len:
                best_len = right - left + 1
                best_start = left
            need[text[left]] += 1
            if need[text[left]] > 0:
                missing += 1
            left += 1
    return "" if best_len == float("inf") else text[best_start:best_start + best_len]


def _longest_valid_parentheses(text):
    stack = [-1]
    best = 0
    for i, ch in enumerate(text):
        if ch == "(":
            stack.append(i)
        else:
            stack.pop()
            if not stack:
                stack.append(i)
            else:
                best = max(best, i - stack[-1])
    return best


# --- Hash maps ---
def _majority_element(nums):
    return Counter(nums).most_common(1)[0][0]


def _can_construct(ransom, magazine):
    r, m = Counter(ransom), Counter(magazine)
    return all(m[ch] >= count for ch, count in r.items())


def _four_sum_count(first, second, third, fourth):
    left = Counter(a + b for a in first for b in second)
    return sum(left[-(c + d)] for c in third for d in fourth)


def _find_max_length_binary(nums):
    first = {0: -1}
    prefix = best = 0
    for i, value in enumerate(nums):
        prefix += 1 if value == 1 else -1
        if prefix in first:
            best = max(best, i - first[prefix])
        else:
            first[prefix] = i
    return best


def _top_k_frequent_words(words, k):
    counts = Counter(words)
    return [word for word, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:k]]


def _find_anagram_indices(text, pattern):
    need = Counter(pattern)
    window = Counter()
    out = []
    for i, ch in enumerate(text):
        window[ch] += 1
        if i >= len(pattern):
            left = text[i - len(pattern)]
            window[left] -= 1
            if window[left] == 0:
                del window[left]
        if i >= len(pattern) - 1 and window == need:
            out.append(i - len(pattern) + 1)
    return out


def _find_substring(text, words):
    if not words:
        return []
    width = len(words[0])
    target = Counter(words)
    total = width * len(words)
    out = []
    for start in range(len(text) - total + 1):
        chunks = Counter(text[start + j:start + j + width] for j in range(0, total, width))
        if chunks == target:
            out.append(start)
    return out


def _max_points_on_line(points):
    if len(points) <= 2:
        return len(points)
    best = 1
    for i, (x1, y1) in enumerate(points):
        slopes = defaultdict(int)
        duplicates = 0
        for x2, y2 in points[i + 1:]:
            dx, dy = x2 - x1, y2 - y1
            if dx == 0 and dy == 0:
                duplicates += 1
                continue
            g = gcd(abs(dx), abs(dy))
            dx //= g
            dy //= g
            if dx < 0 or (dx == 0 and dy < 0):
                dx, dy = -dx, -dy
            slopes[(dx, dy)] += 1
        best = max(best, 1 + duplicates + max(slopes.values(), default=0))
    return best


# --- Stacks ---
def _cal_points(operations):
    stack = []
    for op in operations:
        if op == "C":
            stack.pop()
        elif op == "D":
            stack.append(2 * stack[-1])
        elif op == "+":
            stack.append(stack[-1] + stack[-2])
        else:
            stack.append(int(op))
    return sum(stack)


def _backspace_compare(first, second):
    def build(text):
        out = []
        for ch in text:
            if ch == "#":
                if out:
                    out.pop()
            else:
                out.append(ch)
        return "".join(out)
    return build(first) == build(second)


def _decode_string(text):
    stack = []
    number = 0
    current = ""
    for ch in text:
        if ch.isdigit():
            number = number * 10 + int(ch)
        elif ch == "[":
            stack.append((current, number))
            current, number = "", 0
        elif ch == "]":
            prev, repeat = stack.pop()
            current = prev + current * repeat
        else:
            current += ch
    return current


def _calculate_expression(text):
    stack = []
    number = 0
    sign = "+"
    for i, ch in enumerate(text + "+"):
        if ch.isdigit():
            number = number * 10 + int(ch)
        elif ch in "+-*/":
            if sign == "+":
                stack.append(number)
            elif sign == "-":
                stack.append(-number)
            elif sign == "*":
                stack.append(stack.pop() * number)
            else:
                prev = stack.pop()
                stack.append(int(prev / number))
            sign = ch
            number = 0
    return sum(stack)


def _remove_k_digits(digits, k):
    stack = []
    for ch in digits:
        while k > 0 and stack and stack[-1] > ch:
            stack.pop()
            k -= 1
        stack.append(ch)
    if k > 0:
        stack = stack[:-k]
    result = "".join(stack).lstrip("0")
    return result or "0"


def _next_greater_circular(nums):
    n = len(nums)
    out = [-1] * n
    stack = []
    for i in range(2 * n - 1, -1, -1):
        idx = i % n
        while stack and stack[-1] <= nums[idx]:
            stack.pop()
        if i < n and stack:
            out[idx] = stack[-1]
        stack.append(nums[idx])
    return out


def _calculate_basic(text):
    stack = []
    result = 0
    number = 0
    sign = 1
    for ch in text:
        if ch.isdigit():
            number = number * 10 + int(ch)
        elif ch == "+":
            result += sign * number
            number, sign = 0, 1
        elif ch == "-":
            result += sign * number
            number, sign = 0, -1
        elif ch == "(":
            stack.append(result)
            stack.append(sign)
            result, sign, number = 0, 1, 0
        elif ch == ")":
            result += sign * number
            number = 0
            result *= stack.pop()
            result += stack.pop()
    return result + sign * number


def _sliding_window_maximum(nums, k):
    dq = deque()
    out = []
    for i, value in enumerate(nums):
        while dq and dq[0] <= i - k:
            dq.popleft()
        while dq and nums[dq[-1]] <= value:
            dq.pop()
        dq.append(i)
        if i >= k - 1:
            out.append(nums[dq[0]])
    return out


# --- Linked lists (array representation) ---
def _delete_duplicates_sorted(values):
    out = []
    for value in values:
        if not out or out[-1] != value:
            out.append(value)
    return out


def _has_list_cycle(values, position):
    return bool(values) and 0 <= position < len(values)


def _add_two_numbers(first, second):
    a = int("".join(map(str, reversed(first)))) if first else 0
    b = int("".join(map(str, reversed(second)))) if second else 0
    total = a + b
    if total == 0:
        return [0]
    out = []
    while total:
        out.append(total % 10)
        total //= 10
    return out


def _reorder_list_values(values):
    out = []
    left, right = 0, len(values) - 1
    while left <= right:
        out.append(values[left])
        if left != right:
            out.append(values[right])
        left += 1
        right -= 1
    return out


def _swap_pairs_values(values):
    out = values[:]
    for i in range(0, len(out) - 1, 2):
        out[i], out[i + 1] = out[i + 1], out[i]
    return out


def _partition_list_values(values, target):
    return [v for v in values if v < target] + [v for v in values if v >= target]


def _reverse_k_groups(values, k):
    out = []
    for i in range(0, len(values), k):
        chunk = values[i:i + k]
        out.extend(reversed(chunk) if len(chunk) == k else chunk)
    return out


def _merge_k_sorted_lists(lists):
    out = []
    for row in lists:
        out.extend(row)
    return sorted(out)


# --- Trees (level-order lists with None holes) ---
def _build_tree(values):
    if not values or values[0] is None:
        return None
    root = [values[0], None, None]
    queue = deque([root])
    index = 1
    while queue and index < len(values):
        node = queue.popleft()
        if index < len(values):
            value = values[index]
            index += 1
            if value is not None:
                node[1] = [value, None, None]
                queue.append(node[1])
        if index < len(values):
            value = values[index]
            index += 1
            if value is not None:
                node[2] = [value, None, None]
                queue.append(node[2])
    return root


def _same_tree(a, b):
    ta, tb = _build_tree(a), _build_tree(b)
    def walk(x, y):
        if x is None or y is None:
            return x is y
        return x[0] == y[0] and walk(x[1], y[1]) and walk(x[2], y[2])
    return walk(ta, tb)


def _tree_preorder(level_order):
    root = _build_tree(level_order)
    out = []
    def walk(node):
        if node is None:
            return
        out.append(node[0])
        walk(node[1])
        walk(node[2])
    walk(root)
    return out


def _right_side_view(level_order):
    root = _build_tree(level_order)
    if root is None:
        return []
    out = []
    queue = deque([root])
    while queue:
        out.append(queue[-1][0])
        for _ in range(len(queue)):
            node = queue.popleft()
            for child in (node[1], node[2]):
                if child is not None:
                    queue.append(child)
    return out


def _is_valid_bst(level_order):
    root = _build_tree(level_order)
    values = []
    def inorder(node):
        if node is None:
            return
        inorder(node[1])
        values.append(node[0])
        inorder(node[2])
    inorder(root)
    return all(values[i] < values[i + 1] for i in range(len(values) - 1))


def _zigzag_level_order(level_order):
    root = _build_tree(level_order)
    if root is None:
        return []
    out = []
    queue = deque([root])
    left_to_right = True
    while queue:
        level = []
        for _ in range(len(queue)):
            node = queue.popleft()
            level.append(node[0])
            for child in (node[1], node[2]):
                if child is not None:
                    queue.append(child)
        out.append(level if left_to_right else level[::-1])
        left_to_right = not left_to_right
    return out


def _lowest_common_ancestor(level_order, first, second):
    root = _build_tree(level_order)
    def path(node, target, trail):
        if node is None:
            return None
        trail = trail + [node[0]]
        if node[0] == target:
            return trail
        return path(node[1], target, trail) or path(node[2], target, trail)
    a = path(root, first, []) or []
    b = path(root, second, []) or []
    answer = None
    for x, y in zip(a, b):
        if x != y:
            break
        answer = x
    return answer


def _max_path_sum(level_order):
    root = _build_tree(level_order)
    best = float("-inf")
    def gain(node):
        nonlocal best
        if node is None:
            return 0
        left = max(0, gain(node[1]))
        right = max(0, gain(node[2]))
        best = max(best, node[0] + left + right)
        return node[0] + max(left, right)
    gain(root)
    return int(best) if best != float("-inf") else 0


def _serialize_tree(level_order):
    values = list(level_order)
    while values and values[-1] is None:
        values.pop()
    return ",".join("null" if v is None else str(v) for v in values)


# --- Binary search ---
def _is_perfect_square(n):
    return int(n ** 0.5) ** 2 == n


def _next_greatest_letter(letters, target):
    for letter in letters:
        if letter > target:
            return letter
    return letters[0]


def _search_rotated_duplicates(nums, target):
    return target in nums


def _find_minimum_rotated(nums):
    return min(nums)


def _search_matrix_ii(matrix, target):
    return any(target in row for row in matrix)


def _minimum_ship_capacity(weights, days):
    def fits(capacity):
        used, current = 1, 0
        for weight in weights:
            if current + weight > capacity:
                used += 1
                current = 0
            current += weight
        return used <= days
    low, high = max(weights), sum(weights)
    while low < high:
        mid = (low + high) // 2
        if fits(mid):
            high = mid
        else:
            low = mid + 1
    return low


def _median_two_sorted(first, second):
    merged = sorted([*first, *second])
    n = len(merged)
    if n % 2:
        return float(merged[n // 2])
    return (merged[n // 2 - 1] + merged[n // 2]) / 2


def _split_array_largest_sum(nums, groups):
    def feasible(limit):
        count, current = 1, 0
        for value in nums:
            if current + value > limit:
                count += 1
                current = 0
            current += value
        return count <= groups
    low, high = max(nums), sum(nums)
    while low < high:
        mid = (low + high) // 2
        if feasible(mid):
            high = mid
        else:
            low = mid + 1
    return low


# --- Graphs ---
def _star_graph_center(edges):
    if len(edges) == 1:
        return edges[0][0]
    counts = Counter()
    for a, b in edges:
        counts[a] += 1
        counts[b] += 1
    return counts.most_common(1)[0][0]


def _valid_graph_path(count, edges, source, destination):
    graph = defaultdict(list)
    for a, b in edges:
        graph[a].append(b)
        graph[b].append(a)
    seen = {source}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        if node == destination:
            return True
        for nxt in graph[node]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False


def _find_course_order(count, prerequisites):
    graph = defaultdict(list)
    indegree = [0] * count
    for course, prereq in prerequisites:
        graph[prereq].append(course)
        indegree[course] += 1
    heap = [i for i in range(count) if indegree[i] == 0]
    heap.sort()
    out = []
    while heap:
        node = heappop(heap)
        out.append(node)
        for nxt in graph[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                heappush(heap, nxt)
    return out if len(out) == count else []


def _pacific_atlantic(heights):
    if not heights or not heights[0]:
        return []
    rows, cols = len(heights), len(heights[0])
    pacific = set()
    atlantic = set()
    def bfs(starts, visited):
        queue = deque(starts)
        visited.update(starts)
        while queue:
            r, c = queue.popleft()
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in visited and heights[nr][nc] >= heights[r][c]:
                    visited.add((nr, nc))
                    queue.append((nr, nc))
    bfs([(r, 0) for r in range(rows)] + [(0, c) for c in range(cols)], pacific)
    bfs([(r, cols - 1) for r in range(rows)] + [(rows - 1, c) for c in range(cols)], atlantic)
    return [[r, c] for r in range(rows) for c in range(cols) if (r, c) in pacific and (r, c) in atlantic]


def _word_search_grid(board, word):
    rows, cols = len(board), len(board[0]) if board else 0
    def dfs(r, c, index):
        if index == len(word):
            return True
        if r < 0 or r >= rows or c < 0 or c >= cols or board[r][c] != word[index]:
            return False
        saved = board[r][c]
        board[r][c] = "#"
        found = any(dfs(r + dr, c + dc, index + 1) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        board[r][c] = saved
        return found
    return any(dfs(r, c, 0) for r in range(rows) for c in range(cols))


def _update_matrix(matrix):
    rows, cols = len(matrix), len(matrix[0])
    dist = [[-1] * cols for _ in range(rows)]
    queue = deque()
    for r in range(rows):
        for c in range(cols):
            if matrix[r][c] == 0:
                dist[r][c] = 0
                queue.append((r, c))
    while queue:
        r, c = queue.popleft()
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and dist[nr][nc] == -1:
                dist[nr][nc] = dist[r][c] + 1
                queue.append((nr, nc))
    return dist


def _word_ladder_length(begin_word, end_word, word_list):
    words = set(word_list)
    if end_word not in words:
        return 0
    queue = deque([(begin_word, 1)])
    seen = {begin_word}
    while queue:
        word, steps = queue.popleft()
        if word == end_word:
            return steps
        for i in range(len(word)):
            for ch in "abcdefghijklmnopqrstuvwxyz":
                nxt = word[:i] + ch + word[i + 1:]
                if nxt in words and nxt not in seen:
                    seen.add(nxt)
                    queue.append((nxt, steps + 1))
    return 0


def _alien_dictionary_order(words):
    chars = set("".join(words))
    graph = defaultdict(set)
    indegree = {ch: 0 for ch in chars}
    for first, second in zip(words, words[1:]):
        if len(first) > len(second) and first.startswith(second):
            return ""
        for a, b in zip(first, second):
            if a != b:
                if b not in graph[a]:
                    graph[a].add(b)
                    indegree[b] += 1
                break
    heap = sorted(ch for ch in chars if indegree[ch] == 0)
    out = []
    while heap:
        ch = heappop(heap)
        out.append(ch)
        for nxt in sorted(graph[ch]):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                heappush(heap, nxt)
    return "".join(out) if len(out) == len(chars) else ""


# --- Greedy ---
def _max_profit_multiple(prices):
    return sum(max(0, prices[i + 1] - prices[i]) for i in range(len(prices) - 1))


def _lemonade_change(bills):
    fives = tens = 0
    for bill in bills:
        if bill == 5:
            fives += 1
        elif bill == 10:
            if fives == 0:
                return False
            fives -= 1
            tens += 1
        else:
            if tens:
                tens -= 1
                if fives == 0:
                    return False
                fives -= 1
            elif fives >= 3:
                fives -= 3
            else:
                return False
    return True


def _least_interval_tasks(tasks, cooldown):
    counts = Counter(tasks)
    maximum = max(counts.values())
    most = sum(1 for value in counts.values() if value == maximum)
    return max(len(tasks), (maximum - 1) * (cooldown + 1) + most)


def _merge_intervals(intervals):
    if not intervals:
        return []
    ordered = sorted(intervals)
    out = [list(ordered[0])]
    for start, end in ordered[1:]:
        if start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


def _reconstruct_queue_by_height(people):
    out = []
    for person in sorted(people, key=lambda row: (-row[0], row[1])):
        out.insert(person[1], person)
    return out


def _min_rescue_boats(people, limit):
    ordered = sorted(people)
    left, right, boats = 0, len(ordered) - 1, 0
    while left <= right:
        if ordered[left] + ordered[right] <= limit:
            left += 1
        right -= 1
        boats += 1
    return boats


def _candy_count(ratings):
    n = len(ratings)
    candies = [1] * n
    for i in range(1, n):
        if ratings[i] > ratings[i - 1]:
            candies[i] = candies[i - 1] + 1
    for i in range(n - 2, -1, -1):
        if ratings[i] > ratings[i + 1]:
            candies[i] = max(candies[i], candies[i + 1] + 1)
    return sum(candies)


def _min_refuel_stops(target, start_fuel, stations):
    heap = []
    position = start_fuel
    stops = 0
    index = 0
    stations = sorted(stations)
    while position < target:
        while index < len(stations) and stations[index][0] <= position:
            heappush(heap, -stations[index][1])
            index += 1
        if not heap:
            return -1
        position += -heappop(heap)
        stops += 1
    return stops


# --- Dynamic programming ---
def _fibonacci_number(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def _min_cost_climbing(cost):
    prev, cur = 0, 0
    for i in range(2, len(cost) + 1):
        prev, cur = cur, min(cur + cost[i - 1], prev + cost[i - 2])
    return cur


def _change_combinations(coins, amount):
    dp = [0] * (amount + 1)
    dp[0] = 1
    for coin in coins:
        for value in range(coin, amount + 1):
            dp[value] += dp[value - coin]
    return dp[amount]


def _longest_palindromic_subsequence(text):
    n = len(text)
    if n == 0:
        return 0
    dp = [[0] * n for _ in range(n)]
    for i in range(n - 1, -1, -1):
        dp[i][i] = 1
        for j in range(i + 1, n):
            if text[i] == text[j]:
                dp[i][j] = dp[i + 1][j - 1] + 2 if i + 1 <= j - 1 else 2
            else:
                dp[i][j] = max(dp[i + 1][j], dp[i][j - 1])
    return dp[0][n - 1]


def _unique_paths_with_obstacles(grid):
    rows, cols = len(grid), len(grid[0])
    dp = [[0] * cols for _ in range(rows)]
    if grid[0][0] == 0:
        dp[0][0] = 1
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == 1:
                dp[r][c] = 0
            elif r or c:
                dp[r][c] = (dp[r - 1][c] if r else 0) + (dp[r][c - 1] if c else 0)
    return dp[-1][-1]


def _max_product_subarray(nums):
    best = current_max = current_min = nums[0]
    for value in nums[1:]:
        candidates = (value, current_max * value, current_min * value)
        current_max, current_min = max(candidates), min(candidates)
        best = max(best, current_max)
    return best


def _regex_match(text, pattern):
    m, n = len(text), len(pattern)
    dp = [[False] * (n + 1) for _ in range(m + 1)]
    dp[0][0] = True
    for j in range(2, n + 1):
        if pattern[j - 1] == "*":
            dp[0][j] = dp[0][j - 2]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if pattern[j - 1] in {text[i - 1], "."}:
                dp[i][j] = dp[i - 1][j - 1]
            elif pattern[j - 1] == "*":
                dp[i][j] = dp[i][j - 2]
                if pattern[j - 2] in {text[i - 1], "."}:
                    dp[i][j] = dp[i][j] or dp[i - 1][j]
    return dp[m][n]


def _burst_balloons(nums):
    values = [1, *nums, 1]
    n = len(values)
    dp = [[0] * n for _ in range(n)]
    for length in range(2, n):
        for left in range(n - length):
            right = left + length
            best = 0
            for k in range(left + 1, right):
                best = max(best, values[left] * values[k] * values[right] + dp[left][k] + dp[k][right])
            dp[left][right] = best
    return dp[0][n - 1]


PROBLEMS = [
    # ------------------------------- Arrays -------------------------------
    p("Remove Element Count", "Arrays", "Easy", "removeElementCount", "nums, val",
      "Return how many values in nums are not equal to val.",
      ["Count values while scanning once.", "Compare each element with val.", "Increment a counter only when the element differs from val."],
      "Scan the array and count elements that are not equal to val. The order and original array contents do not matter for the returned count.",
      "O(n)", "O(1)",
      [([[3, 2, 2, 3], 3], None), ([[0, 1, 2, 2, 3, 0, 4, 2], 2], None), ([], 0)],
      lambda nums, val: _remove_element(nums, val), ["Array", "Two pointers"]),
    p("Merge Sorted Arrays", "Arrays", "Easy", "mergeSortedArrays", "first, second",
      "Merge two ascending arrays into one ascending array and return it.",
      ["Both inputs are already sorted.", "Use two pointers to compare the current values.", "Append the remaining tail of whichever input still has values."],
      "Walk both sorted arrays with two indices, appending the smaller current value and advancing that pointer. Append any leftover values at the end.",
      "O(n + m)", "O(n + m)",
      [([[1, 2, 3], [2, 5, 6]], None), ([[], [0]], None), ([[-3, -1], [-2, 4]], None)],
      lambda first, second: _merge_sorted(first, second), ["Array", "Two pointers", "Sorting"]),
    p("Plus One Digits", "Arrays", "Easy", "plusOneDigits", "digits",
      "A non-negative integer is stored as digits most-significant first. Add one and return the resulting digit array.",
      ["Start the carry from the last digit.", "A digit below nine simply increments and ends the carry.", "If every digit was nine, prepend a new leading one."],
      "Walk from right to left carrying one. Turn trailing nines into zeroes; increment the first digit below nine, or prepend one when all digits were nine.",
      "O(n)", "O(n)",
      [([1, 2, 3], None), ([9, 9], None), ([0], None)],
      lambda digits: _plus_one(digits), ["Array", "Math"]),
    p("Summary Ranges", "Arrays", "Medium", "summaryRanges", "nums",
      "Given a sorted array of unique integers, return its ranges as strings. A range is \"a->b\" when consecutive, otherwise \"a\".",
      ["Scan consecutive numbers while they increase by exactly one.", "Track the start of the current run.", "Emit the run when the next number breaks the sequence."],
      "Iterate through the sorted array, extending each run while the next value is current plus one. Format a single value as itself and longer runs as start->end.",
      "O(n)", "O(n)",
      [([0, 1, 2, 4, 5, 7], None), ([0, 2, 3, 4, 6, 8, 9], None), ([], None)],
      lambda nums: _summary_ranges(nums), ["Array", "Two pointers"]),
    p("Rotate Square Matrix", "Arrays", "Medium", "rotateMatrix", "matrix",
      "Rotate an n x n matrix 90 degrees clockwise and return the rotated matrix.",
      ["The cell at row r, column c moves to column n-1-r and row c.", "You can transpose the matrix and then reverse each row.", "Return a new matrix so the input is not mutated."],
      "Build the result row by row: result[r][c] receives original[n-1-c][r]. This performs a 90-degree clockwise rotation without mutating the input.",
      "O(n^2)", "O(n^2)",
      [([[[1, 2, 3], [4, 5, 6], [7, 8, 9]]], None), ([[[1, 2], [3, 4]]], None), ([[[5]]], None)],
      lambda matrix: _rotate_matrix(matrix), ["Array", "Matrix"]),
    p("Set Matrix Zeroes", "Arrays", "Medium", "setMatrixZeroes", "matrix",
      "If a cell is zero, set its entire row and column to zero. Return the resulting matrix.",
      ["Record which rows and columns contain a zero before modifying anything.", "Use sets for the affected row and column indices.", "Rebuild each cell from the recorded sets."],
      "Collect all row indices and column indices that contain a zero. Return a copy where a cell is zero if its row or column was recorded.",
      "O(rows * cols)", "O(rows + cols)",
      [([[[1, 1, 1], [1, 0, 1], [1, 1, 1]]], None), ([[[0, 1, 2, 0], [3, 4, 5, 2], [1, 3, 1, 5]]], None), ([[[1, 2], [3, 4]]], None)],
      lambda matrix: _set_zeroes(matrix), ["Array", "Matrix", "Hash table"]),
    p("First Missing Positive", "Arrays", "Hard", "firstMissingPositive", "nums",
      "Return the smallest positive integer that is not present in nums.",
      ["Only values from 1 through n matter for an array of length n.", "Place each value in its own index or use a set.", "Start searching from one after marking present values."],
      "Insert all values into a set, then start at one and keep incrementing while the value is present. The first absent value is the answer.",
      "O(n)", "O(n)",
      [([1, 2, 0], None), ([3, 4, -1, 1], None), ([7, 8, 9, 11, 12], None)],
      lambda nums: _first_missing_positive(nums), ["Array", "Hash table"]),
    p("Trapping Rain Water", "Arrays", "Hard", "trapRainWater", "heights",
      "Given non-negative bar heights, return how many units of rain water can be trapped after raining.",
      ["Each position holds water up to the smaller of the highest wall on its left and right.", "A two-pointer scan can track left and right maximums.", "Move the pointer on the shorter side inward."],
      "Use two pointers and their running maximum heights. The side with the smaller barrier determines the water level, so advance that pointer and add its trapped water.",
      "O(n)", "O(1)",
      [([0, 1, 0, 2, 1, 0, 1, 3, 2, 1, 2, 1], None), ([4, 2, 0, 3, 2, 5], None), ([], None)],
      lambda heights: _trap_rain_water(heights), ["Array", "Two pointers"]),

    # ------------------------------- Strings -------------------------------
    p("Length of Last Word", "Strings", "Easy", "lastWordLength", "text",
      "Return the length of the last word in text. Words are separated by spaces and trailing spaces should be ignored.",
      ["Trim trailing spaces first.", "Either split on whitespace or scan backwards.", "The answer is the distance from the last space to the end."],
      "Split the text on whitespace and return the length of the final token, or zero when there are no tokens.",
      "O(n)", "O(n)",
      [("Hello World", None), ("   fly me   to   the moon  ", None), ("luffy is still joyboy", None)],
      lambda text: _last_word_length(text), ["String"]),
    p("Find First Occurrence", "Strings", "Easy", "strStrIndex", "haystack, needle",
      "Return the first index where needle occurs in haystack, or -1 when it does not occur.",
      ["Try each possible starting index of haystack.", "Compare the substring with needle.", "Return the smallest matching index immediately."],
      "Scan every possible start in haystack and compare the slice of needle's length; return the first exact match or -1.",
      "O(n * m)", "O(1)",
      [("sadbutsad", "sad"), ("leetcode", "leeto"), ("hello", "ll")],
      lambda haystack, needle: _str_str(haystack, needle), ["String", "Two pointers"]),
    p("Roman Numeral Value", "Strings", "Easy", "romanToInt", "text",
      "Convert a valid Roman numeral string to its integer value.",
      ["Each symbol has a fixed value.", "If a smaller symbol appears before a larger one, subtract it.", "Otherwise add each symbol's value."],
      "Map Roman symbols to values and scan left to right, subtracting a symbol when the next symbol is larger and adding it otherwise.",
      "O(n)", "O(1)",
      [("III", None), ("LVIII", None), ("MCMXCIV", None)],
      lambda text: _roman_to_int(text), ["String", "Hash table"]),
    p("Longest Palindromic Substring", "Strings", "Medium", "longestPalindromicSubstring", "text",
      "Return the longest palindromic substring of text. If several have the same maximum length, return the one that starts earliest.",
      ["Expand around every center, including between two characters.", "Track the best start and length.", "Only replace the best when the new palindrome is strictly longer."],
      "Try every substring, keeping the earliest one whenever a longer palindrome is found. For large inputs expand around centers instead.",
      "O(n^2)", "O(n^2)",
      [("babad", None), ("cbbd", None), ("a", None), ("ac", None)],
      lambda text: _longest_palindromic_substring(text), ["String", "Two pointers", "Dynamic programming"]),
    p("Zigzag Conversion", "Strings", "Medium", "zigzagConvert", "text, rows",
      "Write text in a zigzag pattern across the given number of rows and return it read row by row.",
      ["Track the current row and the direction of movement.", "Flip direction when reaching the top or bottom row.", "Append each character to its row's buffer."],
      "Maintain one string per row, moving down until the last row and up until the first. Concatenate the row strings in order.",
      "O(n)", "O(n)",
      [("PAYPALISHIRING", 3), ("PAYPALISHIRING", 4), ("A", 1)],
      lambda text, rows: _zigzag_convert(text, rows), ["String"]),
    p("String to Integer", "Strings", "Medium", "stringToInteger", "text",
      "Parse text as a 32-bit signed integer: skip leading spaces, accept an optional sign, read initial digits and clamp to the 32-bit range.",
      ["Strip leading whitespace and read one optional sign.", "Consume digits until a non-digit or the end.", "Clamp the result to [-2147483648, 2147483647]."],
      "Validate the prefix as an integer the same way atoi does, then clamp the parsed value to the signed 32-bit limits.",
      "O(n)", "O(1)",
      [("42", None), ("   -42", None), ("4193 with words", None), ("words and 987", None), ("-91283472332", None)],
      lambda text: _string_to_integer(text), ["String"]),
    p("Minimum Window Substring", "Strings", "Hard", "minimumWindowSubstring", "text, target",
      "Return the shortest substring of text containing every character of target with the required frequencies. Return an empty string when none exists.",
      ["Use a sliding window with a frequency map of target.", "Expand right until all required characters are covered.", "Shrink left while the window stays valid and remember the smallest window."],
      "Maintain counts of target characters and expand the right edge until the window covers target. Then shrink from the left while valid, recording the shortest valid window.",
      "O(n + m)", "O(n + m)",
      [("ADOBECODEBANC", "ABC"), ("a", "a"), ("a", "aa")],
      lambda text, target: _minimum_window_substring(text, target), ["String", "Sliding window", "Hash table"]),
    p("Longest Valid Parentheses", "Strings", "Hard", "longestValidParentheses", "text",
      "Return the length of the longest well-formed parentheses substring of text.",
      ["A stack of indices can mark the start of the current valid run.", "Push opening brackets and use closing brackets to measure pairs.", "Track the best length whenever a valid segment closes."],
      "Keep a stack seeded with -1. Push opening indices; on a closing bracket pop and either update the best length from the new top or push the current index as the new boundary.",
      "O(n)", "O(n)",
      [("(()", None), (")()())", None), ("", None)],
      lambda text: _longest_valid_parentheses(text), ["String", "Stack"]),

    # ------------------------------ Hash maps ------------------------------
    p("Majority Element", "Hash maps", "Easy", "majorityElement", "nums",
      "Return the value that appears more than half the time in nums.",
      ["Count every value's frequency.", "The majority value is the one with the largest count.", "Boyer-Moore voting uses constant extra space."],
      "Count occurrences with a hash map and return the value whose count exceeds n / 2.",
      "O(n)", "O(n)",
      [([3, 2, 3], None), ([2, 2, 1, 1, 1, 2, 2], None), ([1], None)],
      lambda nums: _majority_element(nums), ["Array", "Hash table"]),
    p("Ransom Note", "Hash maps", "Easy", "canConstructRansomNote", "ransom, magazine",
      "Return true when every letter of ransom (with multiplicity) can be cut out of magazine.",
      ["Count letters in magazine.", "Decrease those counts for each letter of ransom.", "Fail immediately when a needed count is zero."],
      "Build a frequency map of magazine, then decrement it for each character of ransom. Return false when any character is unavailable.",
      "O(n + m)", "O(1)",
      [("a", "b"), ("aa", "ab"), ("aa", "aab")],
      lambda ransom, magazine: _can_construct(ransom, magazine), ["String", "Hash table"]),
    p("Four Sum Count", "Hash maps", "Medium", "fourSumCount", "first, second, third, fourth",
      "Return the number of index quadruples (i, j, k, l) such that first[i] + second[j] + third[k] + fourth[l] equals zero.",
      ["Split the four arrays into two pairs.", "Count all sums of the first two arrays.", "For each sum of the last two arrays, add the matching negative count."],
      "Store frequencies of first[i] + second[j], then for each third[k] + fourth[l] add the count of its negation.",
      "O(n^2)", "O(n^2)",
      [([[1, 2], [-2, -1], [-1, 2], [0, 2]], None), ([[0], [0], [0], [0]], None), ([[1], [2], [3], [4]], None)],
      lambda first, second, third, fourth: _four_sum_count(first, second, third, fourth), ["Array", "Hash table"]),
    p("Contiguous Balanced Binary Array", "Hash maps", "Medium", "findMaxLengthBinary", "nums",
      "Given a binary array, return the maximum length of a contiguous subarray with an equal number of zeroes and ones.",
      ["Treat zero as -1 and one as +1.", "Equal zeroes and ones mean the prefix sum repeats.", "Store the earliest index of each prefix sum."],
      "Track the running prefix sum after mapping zero to -1 and one to +1. The distance between repeated prefix sums is a balanced subarray; keep the maximum.",
      "O(n)", "O(n)",
      [([0, 1], None), ([0, 1, 0], None), ([0, 0, 1, 0, 1, 1, 0], None), ([0, 1, 0, 1], None)],
      lambda nums: _find_max_length_binary(nums), ["Array", "Hash table", "Prefix sum"]),
    p("Top K Frequent Words", "Hash maps", "Medium", "topKFrequentWords", "words, k",
      "Return the k most frequent words ordered by frequency descending and then alphabetically ascending for ties.",
      ["Count each word's frequency.", "Sort the unique words by count descending and word ascending.", "Take the first k results."],
      "Use a frequency map, sort unique words by the required tie-break order, and return the first k.",
      "O(n log n)", "O(n)",
      [(["i", "love", "leetcode", "i", "love", "coding"], 2), (["the", "day", "is", "sunny", "the", "the", "the", "sunny", "is", "is"], 4), (["a", "b", "c"], 2)],
      lambda words, k: _top_k_frequent_words(words, k), ["String", "Hash table", "Sorting", "Heap"]),
    p("Find All Anagrams", "Hash maps", "Medium", "findAnagramIndices", "text, pattern",
      "Return the starting indices of all substrings of text that are anagrams of pattern.",
      ["Every candidate window has the same length as pattern.", "Maintain character counts for the current window.", "Compare window counts with pattern counts before advancing."],
      "Slide a fixed-size window across text, updating character counts as one character enters and one leaves. Record starting indices whenever the window count map matches pattern.",
      "O(n)", "O(n)",
      [("cbaebabacd", "abc"), ("abab", "ab"), ("a", "b")],
      lambda text, pattern: _find_anagram_indices(text, pattern), ["String", "Hash table", "Sliding window"]),
    p("Substring with All Words", "Hash maps", "Hard", "findSubstring", "text, words",
      "Return every starting index of a substring that is a concatenation of all words in words exactly once, in any order.",
      ["All words have the same length.", "Use a frequency map of the words.", "Slide a window of length words.length * word length and compare chunk counts."],
      "For each possible start, split the candidate window into equal-length chunks and compare its word counts with the required multiset.",
      "O(n * k)", "O(k)",
      [("barfoothefoobarman", ["foo", "bar"]), ("wordgoodgoodgoodbestword", ["word", "good", "best", "word"]), ("barfoofoobarthefoobarman", ["bar", "foo", "the"])],
      lambda text, words: _find_substring(text, words), ["String", "Hash table", "Sliding window"]),
    p("Max Points on a Line", "Hash maps", "Hard", "maxPointsOnLine", "points",
      "Given integer points, return the maximum number of points that lie on one straight line.",
      ["Two points share a line with the current point when their reduced slopes match.", "Represent the slope as a normalized pair using gcd.", "Handle duplicate points separately."],
      "Fix each point, group all later points by their reduced direction vector using gcd, and track the largest group plus any duplicate points.",
      "O(n^2)", "O(n)",
      [([[1, 1], [2, 2], [3, 3]], None), ([[1, 1], [3, 2], [5, 3], [4, 1], [2, 3], [1, 4]], None), ([[0, 0]], None)],
      lambda points: _max_points_on_line(points), ["Array", "Hash table", "Math"]),

    # -------------------------------- Stacks --------------------------------
    p("Baseball Game", "Stacks", "Easy", "calPoints", "operations",
      "Evaluate baseball-game operations: an integer scores that value, C cancels the previous score, D doubles the previous score and + adds the previous two scores. Return the final sum.",
      ["Keep a stack of valid round scores.", "Apply C, D and + using the top of the stack.", "Sum the stack at the end."],
      "Process each operation with a stack: integer pushes the score, C pops, D pushes twice the top, and + pushes the sum of the top two.",
      "O(n)", "O(n)",
      [(["5", "2", "C", "D", "+"], None), (["5", "-2", "4", "C", "D", "9", "+", "+"], None), (["1"], None)],
      lambda operations: _cal_points(operations), ["Array", "Stack"]),
    p("Backspace String Compare", "Strings", "Easy", "backspaceCompare", "first, second",
      "Return true when two strings are equal after applying '#' backspace characters to each.",
      ["Build the final string for each input.", "Pop the last character when seeing '#'.", "Compare the two resulting strings."],
      "Use a list as a stack for each string: normal characters are pushed and '#' removes the most recent character. Compare the final stacks.",
      "O(n + m)", "O(n + m)",
      [("ab#c", "ad#c"), ("ab##", "c#d#"), ("a#c", "b"), ("a##c", "#a#c")],
      lambda first, second: _backspace_compare(first, second), ["String", "Stack", "Two pointers"]),
    p("Decode String", "Strings", "Medium", "decodeString", "text",
      "Decode a string where k[encoded] repeats the encoded substring k times and brackets may be nested.",
      ["Use a stack for previously built strings and repeat counts.", "Read multi-digit numbers fully before '['.", "On ']' combine the previous string with the repeated current one."],
      "Scan characters with a stack of (prefix, repeat). Digits build the repeat count, '[' pushes the current state and ']' concatenates the repeated substring.",
      "O(n * output)", "O(n * output)",
      [("3[a]2[bc]", None), ("3[a2[c]]", None), ("2[abc]3[cd]ef", None)],
      lambda text: _decode_string(text), ["String", "Stack"]),
    p("Basic Calculator II", "Strings", "Medium", "calculateExpression", "text",
      "Evaluate an arithmetic expression containing non-negative integers and +, -, * and / with no parentheses. Division truncates toward zero.",
      ["Parse multi-digit numbers token by token.", "Multiplication and division bind tighter than addition and subtraction.", "Keep a stack of terms and reduce * or / immediately."],
      "Maintain a stack of terms and the pending operator. On * or /, combine the top of the stack with the current number; on + or -, push the signed number. Sum the stack.",
      "O(n)", "O(n)",
      [("3+2*2", None), (" 3/2 ", None), (" 3+5 / 2 ", None), ("14-3/2", None)],
      lambda text: _calculate_expression(text), ["String", "Stack"]),
    p("Remove K Digits", "Strings", "Medium", "removeKDigits", "digits, k",
      "Remove k digits from the string digits to produce the smallest possible non-negative integer. Return the result as a string without leading zeroes.",
      ["A monotonic stack removes larger leading digits greedily.", "Pop while the next digit is smaller and removals remain.", "Strip leading zeroes and trim remaining removals from the end."],
      "Build an increasing stack, popping larger digits when a smaller digit arrives and k > 0. Remove leftover end digits, strip leading zeroes and return \"0\" if empty.",
      "O(n)", "O(n)",
      [("1432219", 3), ("10200", 1), ("10", 2), ("9", 1)],
      lambda digits, k: _remove_k_digits(digits, k), ["String", "Stack", "Greedy"]),
    p("Next Greater Element II", "Stacks", "Medium", "nextGreaterElementsCircular", "nums",
      "For each element in a circular array, return the next strictly greater value scanning forward, or -1 when none exists.",
      ["Scan the array twice to simulate the circle.", "Keep a monotonic decreasing stack of candidate values.", "Resolve each position on its first pass using the stack."],
      "Iterate from 2n - 1 down to 0 over the circular indexing. Pop values no greater than the current value; for indices in the first pass the stack top is the next greater value.",
      "O(n)", "O(n)",
      [([1, 2, 1], None), ([1, 2, 3, 4, 3], None), ([5, 4, 3, 2, 1], None)],
      lambda nums: _next_greater_circular(nums), ["Array", "Stack"]),
    p("Basic Calculator", "Stacks", "Hard", "calculateBasic", "text",
      "Evaluate an arithmetic expression with non-negative integers, +, -, parentheses and spaces.",
      ["Parentheses reset the current result and sign until ')' arrives.", "Store the previous result and sign on a stack at '('.", "Apply unary minus using the current sign."],
      "Scan the expression tracking result, sign and current number. At '(' save the current result and sign on a stack and reset; at ')' fold the completed group back in.",
      "O(n)", "O(n)",
      [("1 + 1", None), (" 2-1 + 2 ", None), ("(1+(4+5+2)-3)+(6+8)", None), ("2-(5-6)", None)],
      lambda text: _calculate_basic(text), ["String", "Stack", "Math"]),
    p("Sliding Window Maximum", "Stacks", "Hard", "slidingWindowMaximum", "nums, k",
      "Return the maximum value in every contiguous window of length k as it slides across nums.",
      ["Use a deque of indices with decreasing values.", "Remove indices that fall out of the window.", "The front of the deque is the current window maximum."],
      "Maintain a deque of indices whose values decrease from front to back. Drop expired indices and smaller values before adding each new index; record the front once the first window is complete.",
      "O(n)", "O(k)",
      [([1, 3, -1, -3, 5, 3, 6, 7], 3), ([1], 1), ([9, 11], 2)],
      lambda nums, k: _sliding_window_maximum(nums, k), ["Array", "Queue", "Sliding window", "Heap"]),

    # ----------------------------- Linked lists -----------------------------
    p("Delete Duplicates from Sorted List", "Linked lists", "Easy", "deleteDuplicatesSorted", "values",
      "Given a sorted linked-list value array, remove duplicates and return the remaining values in order.",
      ["Duplicates are adjacent in sorted order.", "Keep a value only when it differs from the last kept value.", "An empty list stays empty."],
      "Walk the values in order and append a value only when the output is empty or its last value differs.",
      "O(n)", "O(n)",
      [([1, 1, 2], None), ([1, 1, 2, 3, 3], None), ([], None)],
      lambda values: _delete_duplicates_sorted(values), ["Linked list", "Two pointers"]),
    p("Linked List Cycle", "Linked lists", "Easy", "hasListCycle", "values, position",
      "A linked list is represented by its values and the index where the tail connects back. Return true when the list contains a cycle.",
      ["A cycle exists when the tail points to a valid earlier node.", "Position -1 means no connection.", "Check that the position is inside the list."],
      "Return true when position is non-negative and less than the number of nodes, otherwise false.",
      "O(1)", "O(1)",
      [([3, 2, 0, -4], 1), ([1, 2], 0), ([1], -1), ([], -1)],
      lambda values, position: _has_list_cycle(values, position), ["Linked list", "Hash table", "Two pointers"]),
    p("Add Two Numbers", "Linked lists", "Medium", "addTwoNumbersList", "first, second",
      "Two numbers are stored as linked-list values in reverse digit order. Return their sum in the same reversed-digit array form.",
      ["Add digits from the heads with a carry.", "The result length may be one digit longer.", "Trim nothing except normal leading zeroes in the numeric value."],
      "Convert each reversed-digit list to its integer value, add them, and convert the sum back to reversed digits. Zero is represented as [0].",
      "O(n + m)", "O(n + m)",
      [([2, 4, 3], [5, 6, 4]), ([0], [0]), ([9, 9, 9, 9, 9, 9, 9], [9, 9, 9, 9])],
      lambda first, second: _add_two_numbers(first, second), ["Linked list", "Math", "Recursion"]),
    p("Reorder List", "Linked lists", "Medium", "reorderListValues", "values",
      "Reorder the linked-list values as L0, Ln, L1, Ln-1, L2, ... and return them in that order.",
      ["Use two pointers from both ends of the value array.", "Alternate taking from the front and back.", "Stop when the pointers cross."],
      "Take values alternately from the start and the end of the input until the two indices meet or cross.",
      "O(n)", "O(n)",
      [([1, 2, 3, 4], None), ([1, 2, 3, 4, 5], None), ([1], None), ([], None)],
      lambda values: _reorder_list_values(values), ["Linked list", "Two pointers", "Stack"]),
    p("Swap Nodes in Pairs", "Linked lists", "Medium", "swapPairsValues", "values",
      "Swap every two adjacent nodes in a linked list and return the resulting value array.",
      ["Process values in pairs from the head.", "Leave a final unpaired node in place.", "Swap each pair in order."],
      "Iterate in steps of two and swap each adjacent pair, leaving the last element unchanged when the length is odd.",
      "O(n)", "O(n)",
      [([1, 2, 3, 4], None), ([1], None), ([], None)],
      lambda values: _swap_pairs_values(values), ["Linked list", "Recursion"]),
    p("Partition List", "Linked lists", "Medium", "partitionListValues", "values, target",
      "Rearrange the linked-list values so all values less than target come before values greater than or equal to target, preserving relative order in each group.",
      ["Build two stable lists: less-than and greater-or-equal.", "Append values to the correct group in order.", "Concatenate the two groups."],
      "Scan the values and append each to the smaller-than list or the greater-or-equal list. Join the smaller group followed by the greater-or-equal group.",
      "O(n)", "O(n)",
      [([1, 4, 3, 2, 5, 2], 3), ([2, 1], 2), ([], 3)],
      lambda values, target: _partition_list_values(values, target), ["Linked list", "Two pointers"]),
    p("Reverse Nodes in K-Group", "Linked lists", "Hard", "reverseKGroups", "values, k",
      "Reverse the linked-list values in consecutive groups of k nodes. If the final group has fewer than k nodes, leave it unchanged.",
      ["Process the list in fixed blocks of k.", "Reverse only blocks with exactly k values.", "Keep any short tail in its original order."],
      "Split the value array into chunks of k. Reverse each full chunk and append any remaining short chunk unchanged.",
      "O(n)", "O(n)",
      [([1, 2, 3, 4, 5], 2), ([1, 2, 3, 4, 5], 3), ([1, 2, 3], 1), ([], 2)],
      lambda values, k: _reverse_k_groups(values, k), ["Linked list", "Recursion"]),
    p("Merge K Sorted Lists", "Linked lists", "Hard", "mergeKSortedLists", "lists",
      "Merge k sorted linked lists represented as arrays into one sorted array.",
      ["Collect all values or use a heap of list heads.", "Every list is already sorted.", "Return one ascending array."],
      "Flatten the list values and sort them, or repeatedly merge with a min-heap. The result is one ascending array.",
      "O(n log n)", "O(n)",
      [([[1, 4, 5], [1, 3, 4], [2, 6]], None), ([[]], None), ([], None)],
      lambda lists: _merge_k_sorted_lists(lists), ["Linked list", "Heap", "Sorting"]),

    # -------------------------------- Trees --------------------------------
    p("Same Tree", "Trees", "Easy", "isSameTree", "first, second",
      "Given two binary trees encoded in level order with null placeholders, return true when they have the same structure and values.",
      ["Compare roots first, then left subtrees and right subtrees.", "Both missing nodes match.", "One missing and one present does not match."],
      "Build both trees from their level-order arrays and recursively compare values, left children and right children.",
      "O(n)", "O(n)",
      [([1, 2, 3], [1, 2, 3]), ([1, 2], [1, None, 2]), ([1, 2, 1], [1, 1, 2]), ([], [])],
      lambda first, second: _same_tree(first, second), ["Binary tree", "Depth-first search"]),
    p("Tree Preorder Traversal", "Trees", "Easy", "treePreorder", "levelOrder",
      "Return the preorder traversal (root, left, right) of a level-order encoded binary tree.",
      ["Visit the node before its children.", "Recurse left before right.", "Missing nodes are skipped."],
      "Build the tree from the level-order list and append values in root-left-right order.",
      "O(n)", "O(n)",
      [([1, None, 2, 3], None), ([1, 2, 3], None), ([3, 9, 20, None, None, 15, 7], None), ([], None)],
      lambda level_order: _tree_preorder(level_order), ["Binary tree", "Depth-first search", "Stack"]),
    p("Binary Tree Right Side View", "Trees", "Medium", "rightSideView", "levelOrder",
      "Return the values visible from the right side of a binary tree, top to bottom.",
      ["Process the tree level by level.", "The rightmost node of each level is visible.", "Use a queue for BFS."],
      "Run breadth-first search, recording the last node value in each level before adding its children to the queue.",
      "O(n)", "O(n)",
      [([1, 2, 3, None, 5, None, 4], None), ([1, None, 3], None), ([1, 2, 3, 4], None)],
      lambda level_order: _right_side_view(level_order), ["Binary tree", "Breadth-first search", "Queue"]),
    p("Validate Binary Search Tree", "Trees", "Medium", "isValidBst", "levelOrder",
      "Return true when the level-order encoded binary tree is a valid binary search tree.",
      ["An inorder traversal of a valid BST is strictly increasing.", "Check every adjacent pair in that traversal.", "Empty trees are valid."],
      "Build the tree, collect values with an inorder traversal and verify the sequence is strictly increasing.",
      "O(n)", "O(n)",
      [([2, 1, 3], None), ([5, 1, 4, None, None, 3, 6], None), ([1], None), ([], None)],
      lambda level_order: _is_valid_bst(level_order), ["Binary tree", "Depth-first search", "Binary search"]),
    p("Zigzag Level Order", "Trees", "Medium", "zigzagLevelOrder", "levelOrder",
      "Return level-order values where alternate levels are reversed, starting left-to-right on the root level.",
      ["Collect nodes one level at a time.", "Reverse every second level.", "Use a queue and a direction flag."],
      "Run BFS collecting one level per iteration and reverse the collected level when the direction flag is false.",
      "O(n)", "O(n)",
      [([3, 9, 20, None, None, 15, 7], None), ([1], None), ([], None)],
      lambda level_order: _zigzag_level_order(level_order), ["Binary tree", "Breadth-first search", "Queue"]),
    p("Lowest Common Ancestor of a Binary Tree", "Trees", "Medium", "lowestCommonAncestorTree", "levelOrder, first, second",
      "Return the value of the lowest common ancestor of two present node values in a binary tree.",
      ["Find the root-to-node path for each value.", "The answer is the last common value in both paths.", "Stop comparing at the first difference."],
      "Build paths from the root to each target value, then walk both paths together until the values diverge. The last equal value is the lowest common ancestor.",
      "O(n)", "O(n)",
      [([3, 5, 1, 6, 2, 0, 8, None, None, 7, 4], 5, 1), ([3, 5, 1, 6, 2, 0, 8, None, None, 7, 4], 5, 4), ([1, 2], 1, 2)],
      lambda level_order, first, second: _lowest_common_ancestor(level_order, first, second), ["Binary tree", "Depth-first search", "Recursion"]),
    p("Binary Tree Maximum Path Sum", "Trees", "Hard", "maxPathSum", "levelOrder",
      "Return the maximum path sum of any non-empty simple path in a binary tree.",
      ["A path can go through a node using gains from both children.", "Clip negative child gains to zero.", "Track the best path globally while returning the best downward gain."],
      "Recursively compute the maximum downward gain from each node. At each node combine the node value with positive gains from both children and update the global maximum.",
      "O(n)", "O(h)",
      [([-10, 9, 20, None, None, 15, 7], None), ([1, 2, 3], None), ([-3], None), ([-2, -1], None)],
      lambda level_order: _max_path_sum(level_order), ["Binary tree", "Depth-first search", "Dynamic programming"]),
    p("Serialize Binary Tree", "Trees", "Hard", "serializeTree", "levelOrder",
      "Serialize a level-order encoded binary tree into a comma-separated string, trimming trailing null placeholders.",
      ["Keep the given level-order tokens.", "Represent missing nodes as the text null.", "Remove trailing null tokens before joining."],
      "Copy the level-order array, drop trailing nulls and join the remaining tokens with commas, writing null for missing nodes.",
      "O(n)", "O(n)",
      [([1, 2, 3, None, None, 4, 5], None), ([1, None, 2], None), ([], None), ([1, 2, 3], None)],
      lambda level_order: _serialize_tree(level_order), ["Binary tree", "Breadth-first search", "Queue"]),

    # ----------------------------- Binary search -----------------------------
    p("Valid Perfect Square", "Binary search", "Easy", "isPerfectSquare", "n",
      "Return true when n is the square of an integer.",
      ["Binary-search the root between 1 and n.", "Compare the square of the midpoint with n.", "Avoid floating-point checks if you want exactness."],
      "Check the integer square root by binary searching or by testing whether the rounded root squared equals n.",
      "O(log n)", "O(1)",
      [([16], None), ([14], None), ([1], None)],
      lambda n: _is_perfect_square(n), ["Math", "Binary search"]),
    p("Next Greatest Letter", "Strings", "Easy", "nextGreatestLetter", "letters, target",
      "Given sorted letters and a target letter, return the smallest letter strictly greater than target, wrapping to the first letter if none exists.",
      ["Use binary search for the first letter greater than target.", "If the search passes the end, wrap to index zero.", "Comparison is lexicographic on single characters."],
      "Scan or binary search the sorted letters for the first one greater than target, wrapping to letters[0] when all are less than or equal.",
      "O(log n)", "O(1)",
      [([["c", "f", "j"], "a"], None), ([["c", "f", "j"], "c"], None), ([["c", "f", "j"], "k"], None)],
      lambda letters, target: _next_greatest_letter(letters, target), ["Array", "Binary search"]),
    p("Search Rotated Sorted Array II", "Binary search", "Medium", "searchRotatedWithDuplicates", "nums, target",
      "Return true when target exists in a rotated sorted array that may contain duplicates.",
      ["Duplicates make it harder to know which half is sorted.", "When the ends equal the middle, shrink both ends.", "Otherwise discard the non-containing sorted half."],
      "Perform binary search while handling duplicate endpoints by narrowing both sides when they match the middle. Otherwise use the sorted half to decide the next interval.",
      "O(n)", "O(1)",
      [([2, 5, 6, 0, 0, 1, 2], 0), ([2, 5, 6, 0, 0, 1, 2], 3), ([1, 0, 1, 1, 1], 0)],
      lambda nums, target: _search_rotated_duplicates(nums, target), ["Array", "Binary search"]),
    p("Find Minimum in Rotated Array", "Binary search", "Medium", "findMinimumRotated", "nums",
      "Return the minimum value in a rotated sorted array of distinct numbers.",
      ["Compare the middle value with the right end.", "If the middle is larger, the minimum is to the right.", "Otherwise the minimum is at or to the left of the middle."],
      "Binary search with two pointers: when nums[mid] > nums[right], move left to mid + 1, otherwise move right to mid. Return the value at left.",
      "O(log n)", "O(1)",
      [([3, 4, 5, 1, 2], None), ([4, 5, 6, 7, 0, 1, 2], None), ([11, 13, 15, 17], None)],
      lambda nums: _find_minimum_rotated(nums), ["Array", "Binary search"]),
    p("Search Sorted Matrix II", "Binary search", "Medium", "searchMatrixII", "matrix, target",
      "Rows and columns are each sorted ascending. Return true when target appears in the matrix.",
      ["Start at the top-right corner.", "Move left when the current value is too large.", "Move down when it is too small."],
      "Begin at the top-right cell and discard a row or column at each step until the target is found or the indices leave the matrix.",
      "O(rows + cols)", "O(1)",
      [([[[1, 4, 7, 11, 15], [2, 5, 8, 12, 19], [3, 6, 9, 16, 22], [10, 13, 14, 17, 24], [18, 21, 23, 26, 30]], 5], None), ([[[1, 4, 7, 11, 15], [2, 5, 8, 12, 19], [3, 6, 9, 16, 22], [10, 13, 14, 17, 24], [18, 21, 23, 26, 30]], 20], None), ([[[-5]], -5], None)],
      lambda matrix, target: _search_matrix_ii(matrix, target), ["Array", "Binary search", "Matrix"]),
    p("Minimum Ship Capacity", "Binary search", "Medium", "minimumShipCapacity", "weights, days",
      "Packages must be shipped in order within the given number of days. Return the smallest ship capacity that can finish in time.",
      ["The answer lies between the heaviest package and the total weight.", "A candidate capacity can be checked greedily in one pass.", "Binary-search the smallest feasible capacity."],
      "Binary search capacity. For each candidate, greedily fill days in order; if it finishes within the day limit, try smaller.",
      "O(n log sum)", "O(1)",
      [([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 5), ([3, 2, 2, 4, 1, 4], 3), ([1, 2, 3, 1, 1], 4)],
      lambda weights, days: _minimum_ship_capacity(weights, days), ["Array", "Binary search"]),
    p("Median of Two Sorted Arrays", "Binary search", "Hard", "medianTwoSortedArrays", "first, second",
      "Return the median of two sorted arrays as a number.",
      ["Partition both arrays so the left halves have the same total size.", "Binary-search the partition in the shorter array.", "The median is derived from the boundary values."],
      "Use binary search to find a valid partition across both sorted arrays, or merge them for a simpler solution. Handle odd and even total lengths.",
      "O(log(min(m, n)))", "O(1)",
      [([1, 3], [2]), ([1, 2], [3, 4]), ([], [1])],
      lambda first, second: _median_two_sorted(first, second), ["Array", "Binary search", "Divide and conquer"]),
    p("Split Array Largest Sum", "Binary search", "Hard", "splitArrayLargestSum", "nums, groups",
      "Split nums into groups non-empty contiguous subarrays to minimize the largest subarray sum. Return that minimum sum.",
      ["The answer is between the largest element and the total sum.", "Check a candidate limit by greedily counting subarrays.", "Binary-search the smallest feasible limit."],
      "Binary search the answer. A candidate limit is feasible when the array can be split into at most groups subarrays each with sum no greater than the limit.",
      "O(n log sum)", "O(1)",
      [([7, 2, 5, 10, 8], 2), ([1, 2, 3, 4, 5], 2), ([1, 4, 4], 3)],
      lambda nums, groups: _split_array_largest_sum(nums, groups), ["Array", "Binary search", "Dynamic programming"]),

    # ------------------------------- Graphs -------------------------------
    p("Find Center of Star Graph", "Graphs", "Easy", "starGraphCenter", "edges",
      "An undirected star graph has one center connected to every other node. Return the center node.",
      ["The center appears in every edge.", "Compare the endpoints of the first two edges.", "For a single edge, return its first endpoint."],
      "Count node degrees or compare the first two edges: the shared endpoint is the center. A single edge returns its first node.",
      "O(n)", "O(n)",
      [([[1, 2], [2, 3], [4, 2]], None), ([[1, 2], [5, 1], [1, 3], [1, 4]], None), ([[2, 3]], None)],
      lambda edges: _star_graph_center(edges), ["Graph", "Hash table"]),
    p("Find if Path Exists in Graph", "Graphs", "Easy", "validGraphPath", "count, edges, source, destination",
      "An undirected graph has nodes 0 through count-1. Return true when a path exists from source to destination.",
      ["Build an adjacency list from the edges.", "Breadth-first search from the source.", "Stop as soon as the destination is reached."],
      "Build adjacency lists and run BFS from source, returning true when destination is seen and false when the search ends.",
      "O(V + E)", "O(V + E)",
      [(3, [[0, 1], [1, 2], [2, 0]], 0, 2), (6, [[0, 1], [0, 2], [3, 5], [5, 4], [4, 3]], 0, 5), (1, [], 0, 0)],
      lambda count, edges, source, destination: _valid_graph_path(count, edges, source, destination), ["Graph", "Breadth-first search", "Depth-first search"]),
    p("Course Schedule Order", "Graphs", "Medium", "findCourseOrder", "count, prerequisites",
      "Given course prerequisites [course, prerequisite], return a valid completion order using the smallest available course first, or an empty array if impossible.",
      ["Model prerequisites as directed edges.", "Track indegrees and process nodes with zero prerequisites.", "Choosing the smallest ready node makes the order deterministic."],
      "Run Kahn's topological sort with a sorted ready set. If the order contains every course, return it; otherwise a cycle prevents completion.",
      "O(V + E log V)", "O(V + E)",
      [(4, [[1, 0], [2, 0], [3, 1], [3, 2]]), (1, []), (2, [[1, 0], [0, 1]]), (3, [[0, 1], [1, 2], [2, 0]])],
      lambda count, prerequisites: _find_course_order(count, prerequisites), ["Graph", "Breadth-first search", "Topological sort"]),
    p("Pacific Atlantic Water Flow", "Graphs", "Medium", "pacificAtlantic", "heights",
      "Water flows from a cell to adjacent cells of equal or lower height. Return sorted [row, col] coordinates that can reach both the Pacific (top/left) and Atlantic (bottom/right) oceans.",
      ["Search backwards from each ocean's border.", "Water can flow backwards to cells of greater or equal height.", "Return the intersection of cells reachable from both oceans."],
      "Run BFS from all Pacific border cells and from all Atlantic border cells, moving to neighbors with height at least the current height. Return the sorted intersection.",
      "O(rows * cols)", "O(rows * cols)",
      [([[[1, 2, 2, 3, 5], [3, 2, 3, 4, 4], [2, 4, 5, 3, 1], [6, 7, 1, 4, 5], [5, 1, 1, 2, 4]]], None), ([[[1]]], None), ([[[1, 2, 3]]], None)],
      lambda heights: _pacific_atlantic(heights), ["Graph", "Breadth-first search", "Depth-first search", "Matrix"]),
    p("Word Search", "Graphs", "Medium", "wordSearchGrid", "board, word",
      "Return true when word can be built from adjacent cells (horizontally or vertically) in a character grid without reusing a cell.",
      ["Try each cell as the starting position.", "Use DFS with temporary marking so a cell is not reused.", "Backtrack by restoring the cell after exploring."],
      "Depth-first search from every cell, matching word characters and temporarily marking visited cells until the whole word matches.",
      "O(rows * cols * 4^L)", "O(L)",
      [([[["A", "B", "C", "E"], ["S", "F", "C", "S"], ["A", "D", "E", "E"]], "ABCCED"], None), ([[["A", "B", "C", "E"], ["S", "F", "C", "S"], ["A", "D", "E", "E"]], "SEE"], None), ([[["A", "B", "C", "E"], ["S", "F", "C", "S"], ["A", "D", "E", "E"]], "ABCB"], None)],
      lambda board, word: _word_search_grid(board, word), ["Graph", "Depth-first search", "Matrix"]),
    p("01 Matrix Distances", "Graphs", "Medium", "updateMatrix", "matrix",
      "Given a binary matrix, replace each cell with its distance to the nearest zero using 4-directional moves.",
      ["Start a multi-source BFS from every zero cell.", "Explore unvisited neighbors one step further each time.", "The distance array records the first visit."],
      "Seed a queue with all zero cells and mark their distance zero. BFS outward to unvisited neighbors, setting distance to current plus one.",
      "O(rows * cols)", "O(rows * cols)",
      [([[[0, 0, 0], [0, 1, 0], [0, 0, 0]]], None), ([[[0, 0, 0], [0, 1, 0], [1, 1, 1]]], None), ([[[1, 1], [0, 1]]], None)],
      lambda matrix: _update_matrix(matrix), ["Graph", "Breadth-first search", "Matrix"]),
    p("Word Ladder", "Graphs", "Hard", "wordLadderLength", "beginWord, endWord, wordList",
      "Return the length of the shortest transformation sequence from beginWord to endWord changing one letter at a time, with every intermediate word in wordList. Return 0 when impossible.",
      ["Words are nodes and one-letter differences are edges.", "Breadth-first search finds the shortest ladder.", "Generate neighbors by substituting each letter position."],
      "Run BFS from beginWord over dictionary words, generating all one-character mutations and tracking visited words. Return the ladder length when endWord is reached.",
      "O(N * L * 26)", "O(N)",
      [("hit", "cog", ["hot", "dot", "dog", "lot", "log", "cog"]), ("hit", "cog", ["hot", "dot", "dog", "lot", "log"]), ("a", "c", ["a", "b", "c"])],
      lambda begin_word, end_word, word_list: _word_ladder_length(begin_word, end_word, word_list), ["Graph", "Breadth-first search", "String"]),
    p("Alien Dictionary Order", "Graphs", "Hard", "alienDictionaryOrder", "words",
      "Given words sorted lexicographically in an alien language, return a valid character order using the smallest character first when multiple orders exist, or an empty string when invalid.",
      ["Adjacent words reveal ordering edges between their first differing characters.", "Invalid prefix ordering makes the input impossible.", "Topological sort gives the character order."],
      "Build a directed graph and indegrees from adjacent word pairs, detect impossible prefix cases, then run Kahn's topological sort with a sorted ready set.",
      "O(total characters + alphabet edges log alphabet)", "O(alphabet + edges)",
      [(["wrt", "wrf", "er", "ett", "rftt"], None), (["z", "x"], None), (["z", "x", "z"], None), (["abc", "ab"], None)],
      lambda words: _alien_dictionary_order(words), ["Graph", "Topological sort", "String", "Hash table"]),

    # ------------------------------- Greedy -------------------------------
    p("Best Multiple Trades", "Greedy", "Easy", "maxProfitMultiple", "prices",
      "You may buy and sell the same stock multiple times, holding at most one share at a time. Return the maximum profit.",
      ["Capture every upward price movement.", "Buy at a local valley and sell at the next rise.", "Sum all positive day-to-day gains."],
      "Add the positive difference between every consecutive pair of prices. Every upward movement contributes to the maximum profit.",
      "O(n)", "O(1)",
      [([7, 1, 5, 3, 6, 4], None), ([1, 2, 3, 4, 5], None), ([7, 6, 4, 3, 1], None)],
      lambda prices: _max_profit_multiple(prices), ["Array", "Greedy"]),
    p("Lemonade Change", "Greedy", "Easy", "lemonadeChange", "bills",
      "Each lemonade costs 5. Given customer bills in order, return true if you can provide correct change to every customer.",
      ["Track the number of 5 and 10 bills you hold.", "Prefer giving a 10 and a 5 as change for a 20.", "Use three 5s only when no 10 is available."],
      "Maintain counts of 5 and 10 bills. For a 10 give a 5; for a 20 prefer a 10 plus a 5, otherwise give three 5s. Return false when change is impossible.",
      "O(n)", "O(1)",
      [([5, 5, 5, 10, 20], None), ([5, 5, 10, 10, 20], None), ([5, 5, 10], None), ([10, 10], None)],
      lambda bills: _lemonade_change(bills), ["Array", "Greedy"]),
    p("Task Scheduler", "Greedy", "Medium", "leastIntervalTasks", "tasks, cooldown",
      "Given task labels and a cooldown, return the minimum intervals needed to finish all tasks with at least cooldown intervals between identical tasks.",
      ["The most frequent task determines the lower bound.", "Arrange max-frequency tasks with gaps of cooldown.", "Fill gaps with other tasks or idle slots."],
      "Compute the maximum frequency and how many tasks share it. The answer is the larger of the task count and (maxFreq - 1) * (cooldown + 1) + maxCount.",
      "O(n)", "O(1)",
      [(["A", "A", "A", "B", "B", "B"], 2), (["A", "A", "A", "B", "B", "B"], 0), (["A", "A", "A", "A", "A", "A", "B", "C", "D", "E", "F", "G"], 2)],
      lambda tasks, cooldown: _least_interval_tasks(tasks, cooldown), ["Array", "Hash table", "Greedy", "Heap"]),
    p("Merge Intervals", "Greedy", "Medium", "mergeIntervals", "intervals",
      "Merge overlapping intervals and return the non-overlapping result in ascending order.",
      ["Sort intervals by start.", "Merge the next interval when it starts before the current one ends.", "Touching intervals with equal end and start merge."],
      "Sort by start, then scan while extending the last merged interval's end whenever the next start is at most that end.",
      "O(n log n)", "O(n)",
      [([[1, 3], [2, 6], [8, 10], [15, 18]], None), ([[1, 4], [4, 5]], None), ([[1, 4], [0, 4]], None), ([], None)],
      lambda intervals: _merge_intervals(intervals), ["Array", "Greedy", "Sorting"]),
    p("Queue Reconstruction by Height", "Greedy", "Medium", "reconstructQueueByHeight", "people",
      "Each person is [height, k] where k is how many people in front have height >= this height. Return a valid queue.",
      ["Process taller people first.", "People with the same height are ordered by k ascending.", "Insert each person at their k index."],
      "Sort by height descending and k ascending, then insert each person at index k in the result list.",
      "O(n^2)", "O(n)",
      [([[7, 0], [4, 4], [7, 1], [5, 0], [6, 1], [5, 2]], None), ([[6, 0], [5, 0], [4, 0]], None), ([[1, 0]], None)],
      lambda people: _reconstruct_queue_by_height(people), ["Array", "Greedy", "Sorting"]),
    p("Boats to Save People", "Greedy", "Medium", "minRescueBoats", "people, limit",
      "Each boat carries at most two people whose combined weight is at most the limit. Return the minimum number of boats.",
      ["Sort people by weight.", "Pair the heaviest remaining person with the lightest if possible.", "Move two pointers inward."],
      "Sort weights and use two pointers. If the lightest plus heaviest fits, move both; otherwise send the heaviest alone. Count each step as one boat.",
      "O(n log n)", "O(n)",
      [([1, 2], 3), ([3, 2, 2, 1], 3), ([3, 5, 3, 4], 5)],
      lambda people, limit: _min_rescue_boats(people, limit), ["Array", "Greedy", "Two pointers", "Sorting"]),
    p("Candy Distribution", "Greedy", "Hard", "candyCount", "ratings",
      "Children stand in a line with ratings. Each child needs at least one candy and a higher-rated child must get more than an adjacent lower-rated child. Return the minimum total candies.",
      ["Give every child one candy initially.", "Sweep left to right for increasing sequences.", "Sweep right to left for decreasing sequences and keep the larger requirement."],
      "Initialize one candy per child. Sweep left to right adding one when ratings rise, then sweep right to left adding one when ratings fall, taking the maximum per position. Sum the result.",
      "O(n)", "O(n)",
      [([1, 0, 2], None), ([1, 2, 2], None), ([1, 3, 2, 2, 1], None)],
      lambda ratings: _candy_count(ratings), ["Array", "Greedy"]),
    p("Minimum Refueling Stops", "Greedy", "Hard", "minRefuelStops", "target, startFuel, stations",
      "A car starts with startFuel and must reach target. Stations give fuel at positions. Return the minimum refueling stops, or -1 if impossible.",
      ["Drive as far as possible before stopping.", "Keep available stations in a max-heap.", "Refuel from the largest available station only when needed."],
      "Sweep stations by position, pushing fuel amounts of reachable stations into a max-heap. When fuel is insufficient, take the largest available fuel and count a stop.",
      "O(n log n)", "O(n)",
      [(1, 1, []), (100, 1, [[10, 100]]), (100, 10, [[10, 60], [20, 30], [30, 30], [60, 40]]), (100, 50, [[25, 50], [50, 25]])],
      lambda target, start_fuel, stations: _min_refuel_stops(target, start_fuel, stations), ["Array", "Greedy", "Heap"]),

    # -------------------------- Dynamic programming --------------------------
    p("Fibonacci Number", "Dynamic programming", "Easy", "fibonacciNumber", "n",
      "Return the nth Fibonacci number where F(0) = 0 and F(1) = 1.",
      ["Each value is the sum of the previous two.", "Only two previous values need to be stored.", "Update both values in one loop."],
      "Iterate from 1 to n keeping two consecutive Fibonacci values and returning the current value after n steps.",
      "O(n)", "O(1)",
      [([2], None), ([3], None), ([10], None), ([0], None)],
      lambda n: _fibonacci_number(n), ["Math", "Dynamic programming", "Recursion"]),
    p("Minimum Cost Climbing Stairs", "Dynamic programming", "Easy", "minCostClimbingStairs", "cost",
      "Each step has a cost. From a step you may climb one or two steps. Return the minimum cost to reach the top, starting from step 0 or step 1.",
      ["The cost to reach step i is its cost plus the cheaper of the previous two states.", "The top is one step beyond the last cost.", "Keep only the last two DP values."],
      "Let dp[i] be the minimum cost to reach step i. Transition from dp[i-1] and dp[i-2] using cost[i]. The final answer is min(dp[n-1], dp[n-2]).",
      "O(n)", "O(1)",
      [([10, 15, 20], None), ([1, 100, 1, 1, 1, 100, 1, 1, 100, 1], None), ([0, 0], None)],
      lambda cost: _min_cost_climbing(cost), ["Array", "Dynamic programming"]),
    p("Coin Change Combinations", "Dynamic programming", "Medium", "changeCombinations", "coins, amount",
      "Return the number of combinations of the given coins that sum to amount. Each coin type may be used any number of times.",
      ["Process coin types one at a time.", "For each coin, iterate amounts upward so it can be reused.", "dp[0] starts at one empty combination."],
      "Use a one-dimensional dp array where dp[x] counts combinations summing to x. For each coin, add dp[x - coin] for x from coin to amount.",
      "O(coins * amount)", "O(amount)",
      [([1, 2, 5], 5), ([2], 3), ([10], 10), ([1, 2], 3)],
      lambda coins, amount: _change_combinations(coins, amount), ["Array", "Dynamic programming"]),
    p("Longest Palindromic Subsequence", "Dynamic programming", "Medium", "longestPalindromicSubsequence", "text",
      "Return the length of the longest subsequence of text that is a palindrome.",
      ["Compare the first and last characters of a range.", "If they match, add two to the inner range's answer.", "Otherwise drop one end and take the larger result."],
      "Fill a 2D interval dp table. Matching endpoints extend the inner palindrome by two; otherwise take the best of skipping either endpoint.",
      "O(n^2)", "O(n^2)",
      [("bbbab", None), ("cbbd", None), ("a", None), ("", None)],
      lambda text: _longest_palindromic_subsequence(text), ["String", "Dynamic programming"]),
    p("Unique Paths with Obstacles", "Dynamic programming", "Medium", "uniquePathsWithObstacles", "grid",
      "Count paths from top-left to bottom-right moving only right or down, where 1 marks an obstacle and 0 is open.",
      ["Obstacle cells have zero paths.", "Each open cell receives paths from above and from the left.", "Start at one for the top-left if it is open."],
      "Fill a 2D dp grid row by row. Blocked cells add zero; other cells sum their top and left neighbors, with dp[0][0] = 1 when open.",
      "O(rows * cols)", "O(rows * cols)",
      [([[[0, 0, 0], [0, 1, 0], [0, 0, 0]]], None), ([[[0, 1], [0, 0]]], None), ([[[1]]], None), ([[[0]]], None)],
      lambda grid: _unique_paths_with_obstacles(grid), ["Array", "Dynamic programming", "Matrix"]),
    p("Maximum Product Subarray", "Dynamic programming", "Medium", "maxProductSubarray", "nums",
      "Return the product of the contiguous subarray with the largest product.",
      ["Negative numbers can flip the minimum product into the maximum.", "Track both the current maximum and minimum product.", "Update the global best from the current maximum."],
      "Maintain the maximum and minimum product ending at each position. For each new value, compute candidates from the previous max, previous min and value itself.",
      "O(n)", "O(1)",
      [([2, 3, -2, 4], None), ([-2, 0, -1], None), ([-2, 3, -4], None), ([0, 2], None)],
      lambda nums: _max_product_subarray(nums), ["Array", "Dynamic programming"]),
    p("Regular Expression Matching", "Dynamic programming", "Hard", "regularExpressionMatch", "text, pattern",
      "Implement regular expression matching where '.' matches any character and '*' matches zero or more of the preceding element. Return true when the whole text matches the pattern.",
      ["Define dp[i][j] for the first i text characters and first j pattern characters.", "A '*' can match zero occurrences or one more of the preceding element.", "Match literal characters and '.' directly."],
      "Fill a 2D boolean dp table. Handle the empty-pattern base for '*', then transition by matching a single character or skipping/extending a '*' group.",
      "O(m * n)", "O(m * n)",
      [("aa", "a"), ("aa", "a*"), ("ab", ".*"), ("aab", "c*a*b"), ("mississippi", "mis*is*p*.")],
      lambda text, pattern: _regex_match(text, pattern), ["String", "Dynamic programming", "Recursion"]),
    p("Burst Balloons", "Dynamic programming", "Hard", "burstBalloons", "nums",
      "Bursting balloon i gives nums[left] * nums[i] * nums[right] where left and right are the remaining neighbors. Return the maximum coins obtainable.",
      ["Think of the last balloon burst in an interval instead of the first.", "Add virtual boundary balloons with value one.", "Interval DP combines left and right subproblems."],
      "Use interval DP on a padded array with 1 at both ends. For each interval, try each balloon as the last one burst and combine its coin value with both subintervals.",
      "O(n^3)", "O(n^2)",
      [([3, 1, 5, 8], None), ([1, 5], None), ([1], None)],
      lambda nums: _burst_balloons(nums), ["Array", "Dynamic programming"]),
]


# Typed signatures drive test normalisation, per-language starter code and the
# Java/C++ runner harness. Type names are shared with the catalog generator.
SIGNATURES: dict[str, tuple[list[str], str]] = {
    "removeElementCount": (["int[]", "int"], "int"),
    "mergeSortedArrays": (["int[]", "int[]"], "int[]"),
    "plusOneDigits": (["int[]"], "int[]"),
    "summaryRanges": (["int[]"], "string[]"),
    "rotateMatrix": (["int[][]"], "int[][]"),
    "setMatrixZeroes": (["int[][]"], "int[][]"),
    "firstMissingPositive": (["int[]"], "int"),
    "trapRainWater": (["int[]"], "int"),
    "lastWordLength": (["string"], "int"),
    "strStrIndex": (["string", "string"], "int"),
    "romanToInt": (["string"], "int"),
    "longestPalindromicSubstring": (["string"], "string"),
    "zigzagConvert": (["string", "int"], "string"),
    "stringToInteger": (["string"], "int"),
    "minimumWindowSubstring": (["string", "string"], "string"),
    "longestValidParentheses": (["string"], "int"),
    "majorityElement": (["int[]"], "int"),
    "canConstructRansomNote": (["string", "string"], "bool"),
    "fourSumCount": (["int[]", "int[]", "int[]", "int[]"], "int"),
    "findMaxLengthBinary": (["int[]"], "int"),
    "topKFrequentWords": (["string[]", "int"], "string[]"),
    "findAnagramIndices": (["string", "string"], "int[]"),
    "findSubstring": (["string", "string[]"], "int[]"),
    "maxPointsOnLine": (["int[][]"], "int"),
    "calPoints": (["string[]"], "int"),
    "backspaceCompare": (["string", "string"], "bool"),
    "decodeString": (["string"], "string"),
    "calculateExpression": (["string"], "int"),
    "removeKDigits": (["string", "int"], "string"),
    "nextGreaterElementsCircular": (["int[]"], "int[]"),
    "calculateBasic": (["string"], "int"),
    "slidingWindowMaximum": (["int[]", "int"], "int[]"),
    "deleteDuplicatesSorted": (["int[]"], "int[]"),
    "hasListCycle": (["int[]", "int"], "bool"),
    "addTwoNumbersList": (["int[]", "int[]"], "int[]"),
    "reorderListValues": (["int[]"], "int[]"),
    "swapPairsValues": (["int[]"], "int[]"),
    "partitionListValues": (["int[]", "int"], "int[]"),
    "reverseKGroups": (["int[]", "int"], "int[]"),
    "mergeKSortedLists": (["int[][]"], "int[]"),
    "isSameTree": (["int?[]", "int?[]"], "bool"),
    "treePreorder": (["int?[]"], "int[]"),
    "rightSideView": (["int?[]"], "int[]"),
    "isValidBst": (["int?[]"], "bool"),
    "zigzagLevelOrder": (["int?[]"], "int[][]"),
    "lowestCommonAncestorTree": (["int?[]", "int", "int"], "int"),
    "maxPathSum": (["int?[]"], "int"),
    "serializeTree": (["int?[]"], "string"),
    "isPerfectSquare": (["int"], "bool"),
    "nextGreatestLetter": (["char[]", "char"], "char"),
    "searchRotatedWithDuplicates": (["int[]", "int"], "bool"),
    "findMinimumRotated": (["int[]"], "int"),
    "searchMatrixII": (["int[][]", "int"], "bool"),
    "minimumShipCapacity": (["int[]", "int"], "int"),
    "medianTwoSortedArrays": (["int[]", "int[]"], "double"),
    "splitArrayLargestSum": (["int[]", "int"], "int"),
    "starGraphCenter": (["int[][]"], "int"),
    "validGraphPath": (["int", "int[][]", "int", "int"], "bool"),
    "findCourseOrder": (["int", "int[][]"], "int[]"),
    "pacificAtlantic": (["int[][]"], "int[][]"),
    "wordSearchGrid": (["char[][]", "string"], "bool"),
    "updateMatrix": (["int[][]"], "int[][]"),
    "wordLadderLength": (["string", "string", "string[]"], "int"),
    "alienDictionaryOrder": (["string[]"], "string"),
    "maxProfitMultiple": (["int[]"], "int"),
    "lemonadeChange": (["int[]"], "bool"),
    "leastIntervalTasks": (["char[]", "int"], "int"),
    "mergeIntervals": (["int[][]"], "int[][]"),
    "reconstructQueueByHeight": (["int[][]"], "int[][]"),
    "minRescueBoats": (["int[]", "int"], "int"),
    "candyCount": (["int[]"], "int"),
    "minRefuelStops": (["int", "int", "int[][]"], "int"),
    "fibonacciNumber": (["int"], "int"),
    "minCostClimbingStairs": (["int[]"], "int"),
    "changeCombinations": (["int[]", "int"], "int"),
    "longestPalindromicSubsequence": (["string"], "int"),
    "uniquePathsWithObstacles": (["int[][]"], "int"),
    "maxProductSubarray": (["int[]"], "int"),
    "regularExpressionMatch": (["string", "string"], "bool"),
    "burstBalloons": (["int[]"], "int"),
}

TYPE_DEPTH = {
    "int": 0, "double": 0, "bool": 0, "char": 0, "string": 0,
    "int?": 0, "double?": 0, "bool?": 0, "char?": 0, "string?": 0,
    "int[]": 1, "double[]": 1, "bool[]": 1, "char[]": 1, "string[]": 1, "int?[]": 1,
    "int[][]": 2, "double[][]": 2, "bool[][]": 2, "char[][]": 2, "string[][]": 2,
    "map<char,int>": 0, "map<string,int>": 0, "map<int,int>": 0,
}


def value_depth(value) -> int:
    if isinstance(value, list):
        return 1 + max((value_depth(item) for item in value), default=0)
    return 0


def normalize_args(item) -> list[dict]:
    """Return [{args, expected}] using the typed signature to disambiguate the
    compact test literals used in this file."""
    types, _returns = SIGNATURES[item["function_name"]]
    arity = len(types)
    rows: list[dict] = []
    for raw in item["tests_args"]:
        if not isinstance(raw, tuple):
            raise ValueError(f"{item['title']}: test case must be a tuple: {raw!r}")
        if arity == 1:
            if len(raw) != 2:
                raise ValueError(f"{item['title']}: single-argument test must be (arg, None): {raw!r}")
            value = raw[0]
            depth = TYPE_DEPTH[types[0]]
            if isinstance(value, list) and len(value) == 1 and value_depth(value) == depth + 1:
                args = list(value)
            else:
                args = [value]
        elif len(raw) == 2 and raw[1] is None and isinstance(raw[0], list) and len(raw[0]) == arity:
            args = list(raw[0])
        elif len(raw) == arity:
            args = list(raw)
        elif len(raw) == 2 and arity == 2:
            args = list(raw)
        else:
            raise ValueError(f"{item['title']}: cannot interpret test case {raw!r} for {arity} parameters")
        if len(args) != arity:
            raise ValueError(f"{item['title']}: expected {arity} arguments, got {len(args)}: {raw!r}")
        expected = item["ref"](*args)
        # Round-trip through JSON to make sure every expected value is encodable
        # and to copy mutable structures before they are reused as test args.
        json.dumps(expected, allow_nan=False)
        rows.append({"args": json.loads(json.dumps(args)), "expected": json.loads(json.dumps(expected))})
    return rows


def build_details(item):
    return {
        "approach": item["approach"],
        "time_complexity": item["time"],
        "space_complexity": item["space"],
        "tags": list(dict.fromkeys([TOPIC_TAGS[item["topic"]], *item["tags"]])),
        "constraints": [
            "Inputs follow the parameter names and types shown in the function signature.",
            "All test cases are chosen to fit the stated time complexity within the runner timeout.",
            f"Target complexity: {item['time']} time and {item['space']} extra space.",
        ],
        "edge_cases": list(TOPIC_EDGE_CASES[item["topic"]]),
    }


def build_row(item):
    tests = normalize_args(item)
    parameters = [name.strip() for name in item["parameters"].split(",") if name.strip()]
    types, returns = SIGNATURES[item["function_name"]]
    if len(parameters) != len(types):
        raise ValueError(f"{item['title']}: parameters do not match signature types")
    hint = item["hints"][0]
    details = build_details(item)
    return {
        "id": slug(item["title"]),
        "title": item["title"],
        "topic": item["topic"],
        "difficulty": item["difficulty"],
        "function_name": item["function_name"],
        "parameters": item["parameters"],
        "prompt": item["prompt"],
        "hint": hint,
        "tests": tests,
        "enrichment": {
            "hint2": item["hints"][1],
            "hint3": item["hints"][2],
            "approach": item["approach"],
            "time": item["time"],
            "space": item["space"],
            "tags": details["tags"],
            "constraints": details["constraints"],
            "edge_cases": details["edge_cases"],
            "signature": {
                "params": [{"name": name, "type": typ} for name, typ in zip(parameters, types)],
                "returns": returns,
            },
        },
    }


def js_seed_line(row) -> str:
    tests = ", ".join(
        f"test({json.dumps(case['args'], ensure_ascii=False, separators=(',', ':'))}, "
        f"{json.dumps(case['expected'], ensure_ascii=False, separators=(',', ':'))})"
        for case in row["tests"]
    )
    return (
        "  seed("
        + ", ".join([
            json.dumps(row["title"], ensure_ascii=False),
            json.dumps(row["topic"], ensure_ascii=False),
            json.dumps(row["function_name"], ensure_ascii=False),
            json.dumps(row["parameters"], ensure_ascii=False),
            json.dumps(row["prompt"], ensure_ascii=False),
            json.dumps(row["hint"], ensure_ascii=False),
            f"[{tests}]",
            json.dumps(row["difficulty"], ensure_ascii=False),
        ])
        + "),"
    )


def update_problems_ts(rows) -> None:
    source = PROBLEMS_TS.read_text(encoding="utf-8")
    block = "\n".join([
        EXTRA_BLOCK_START,
        "const extraSeeds: SeedInput[] = [",
        *(js_seed_line(row) for row in rows),
        "];",
        EXTRA_BLOCK_END,
    ])
    if EXTRA_BLOCK_START in source and EXTRA_BLOCK_END in source:
        pattern = re.compile(
            re.escape(EXTRA_BLOCK_START) + r".*?" + re.escape(EXTRA_BLOCK_END), re.DOTALL,
        )
        updated = pattern.sub(lambda _match: block, source, count=1)
    else:
        marker = "\nconst topicPositions"
        index = source.find(marker)
        if index == -1:
            raise SystemExit("Could not find topicPositions marker in codingLabProblems.ts")
        updated = source[:index] + "\n" + block + "\n" + source[index:]
    PROBLEMS_TS.write_text(updated, encoding="utf-8")


def main():
    if len(PROBLEMS) != 80:
        raise SystemExit(f"Expected 80 additional problems, found {len(PROBLEMS)}")

    rows = [build_row(item) for item in PROBLEMS]
    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids):
        raise SystemExit("Duplicate id among generated problems")

    enrichment = {row["id"]: row["enrichment"] for row in rows}
    base_enrichment_path = ROOT / "scripts" / "coding-lab-enrichment.json"
    base = json.loads(base_enrichment_path.read_text(encoding="utf-8"))
    duplicates = sorted(set(base) & set(enrichment))
    if duplicates:
        raise SystemExit(f"Generated problem ids collide with base catalog: {duplicates}")

    fn_counts = Counter(row["function_name"] for row in rows)
    dupes = [fn for fn, count in fn_counts.items() if count > 1]
    if dupes:
        raise SystemExit(f"Duplicate generated function names: {dupes}")

    EXTRA_ENRICHMENT.write_text(
        json.dumps(enrichment, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    update_problems_ts(rows)

    counts = Counter(row["difficulty"] for row in rows)
    topics = Counter(row["topic"] for row in rows)
    tests_total = sum(len(row["tests"]) for row in rows)
    print(f"Wrote {len(rows)} generated problems ({tests_total} tests)")
    print(f"Difficulty: {dict(counts)}")
    print(f"Topics: {dict(topics)}")
    print(f"Updated {PROBLEMS_TS.relative_to(ROOT)} and {EXTRA_ENRICHMENT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
