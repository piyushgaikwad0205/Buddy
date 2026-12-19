"""Curated Data Structure & Algorithm (DSA) step-by-step visualization catalog for Canvas."""

from __future__ import annotations

from typing import Any
import re


def re_match_dfs(lower: str) -> bool:
    return bool(re.search(r"\b(dfs|dsf|depth[\s-]*first)\b", lower))


def build_binary_search_steps(values: list[int], target: int) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    low, high = 0, len(values) - 1
    while low <= high:
        mid = (low + high) // 2
        val = values[mid]
        if val == target:
            steps.append(
                {
                    "values": list(values),
                    "pointers": {"low": low, "mid": mid, "high": high},
                    "found": mid,
                    "message": f"mid={mid} (arr[{mid}]={val}) == target {target} — FOUND!",
                }
            )
            return steps
        elif val < target:
            steps.append(
                {
                    "values": list(values),
                    "pointers": {"low": low, "mid": mid, "high": high},
                    "message": f"mid={mid} (arr[{mid}]={val}) < {target} → discard left half (low = {mid + 1})",
                }
            )
            low = mid + 1
        else:
            steps.append(
                {
                    "values": list(values),
                    "pointers": {"low": low, "mid": mid, "high": high},
                    "message": f"mid={mid} (arr[{mid}]={val}) > {target} → discard right half (high = {mid - 1})",
                }
            )
            high = mid - 1
    steps.append(
        {
            "values": list(values),
            "pointers": {},
            "message": f"Target {target} not found in array.",
        }
    )
    return steps


def build_bubble_sort_steps(values: list[int]) -> list[dict[str, Any]]:
    arr = list(values)
    steps: list[dict[str, Any]] = [
        {"values": list(arr), "pointers": {}, "message": f"Initial array: {arr}"}
    ]
    n = len(arr)
    for i in range(n):
        for j in range(0, n - i - 1):
            swapped = False
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
                swapped = True
            steps.append(
                {
                    "values": list(arr),
                    "pointers": {"i": j, "j": j + 1},
                    "message": (
                        f"Swapped index {j} and {j + 1} → {arr}"
                        if swapped
                        else f"Compared index {j} ({arr[j]}) and {j + 1} ({arr[j + 1]}) — keep order"
                    ),
                }
            )
    steps.append({"values": list(arr), "pointers": {}, "found": -1, "message": f"Sorted: {arr}"})
    return steps[:24]


def build_dfs_tree_steps(adj: dict[str, list[str]], root: str) -> list[dict[str, Any]]:
    """Real recursive Depth-First Search (pre-order) producing exact stack & visited events."""
    node_order = list(adj.keys())
    idx_map = {n: i for i, n in enumerate(node_order)}
    visited: list[str] = []
    stack: list[str] = []
    steps: list[dict[str, Any]] = []

    def dfs(u: str) -> None:
        stack.append(u)
        visited.append(u)
        steps.append(
            {
                "values": node_order,
                "pointers": {"curr": idx_map[u]},
                "visited": [idx_map[v] for v in visited],
                "stack": list(stack),
                "message": f"Visit {u} | Order: {' → '.join(visited)} | Stack: {stack}",
            }
        )
        for nxt in adj.get(u, []):
            if nxt not in visited:
                dfs(nxt)
        stack.pop()
        if stack:
            parent = stack[-1]
            steps.append(
                {
                    "values": node_order,
                    "pointers": {"curr": idx_map[parent]},
                    "visited": [idx_map[v] for v in visited],
                    "stack": list(stack),
                    "message": f"Backtrack from {u} to {parent} | Stack: {stack}",
                }
            )

    dfs(root)
    steps.append(
        {
            "values": node_order,
            "pointers": {},
            "visited": [idx_map[v] for v in visited],
            "stack": [],
            "found": idx_map[visited[-1]],
            "message": f"DFS complete! Traversal order: {' → '.join(visited)}",
        }
    )
    return steps


def resolve_dsa_preset(text: str) -> dict[str, Any] | None:
    lower = text.lower()
    wants_viz = bool(re.search(r"\b(visual\w*|animat\w*|step[\s-]*by[\s-]*step|simulat\w*|diagram|stage)\b", lower))
    wants_code_only = bool(re.search(r"\b(write|implement|code|script|program|python|javascript|typescript|rust|c\+\+|java)\b", lower)) and not wants_viz
    if wants_code_only:
        return None
    if re_match_dfs(lower):
        adj = {
            "A": ["B", "C"],
            "B": ["D", "E"],
            "C": ["F", "G"],
            "D": [],
            "E": [],
            "F": [],
            "G": [],
        }
        return {
            "id": "dfs_tree_viz",
            "title": "Depth-First Search (DFS) Tree Traversal",
            "kind": "tree",
            "values": list(adj.keys()),
            "target": "Pre-order",
            "steps": build_dfs_tree_steps(adj, "A"),
            "code": (
                "tree = {\n"
                "    'A': ['B', 'C'],\n"
                "    'B': ['D', 'E'],\n"
                "    'C': ['F', 'G'],\n"
                "    'D': [], 'E': [], 'F': [], 'G': [],\n"
                "}\n\n"
                "def dfs(node, visited=None):\n"
                "    if visited is None:\n"
                "        visited = []\n"
                "    visited.append(node)\n"
                "    print('Visit:', node, '| Order:', ' -> '.join(visited))\n"
                "    for child in tree[node]:\n"
                "        if child not in visited:\n"
                "            dfs(child, visited)\n"
                "    return visited\n\n"
                "print('DFS Result:', dfs('A'))\n"
            ),
        }
    if re.search(r"\bbinary\s+search\b(?!\s+tree)", lower) or (
        re.search(r"\barray\b", lower) and re.search(r"\bstep\b", lower) and re.search(r"\bsearch\b", lower)
    ):
        vals = [1, 3, 5, 7, 9, 11, 13]
        target = 13  # 3 real steps: mid=3(7) -> mid=5(11) -> mid=6(13 FOUND)
        return {
            "id": "binary_search_viz",
            "title": "Binary Search Step-by-Step Array Visualizer",
            "kind": "array",
            "values": vals,
            "target": target,
            "steps": build_binary_search_steps(vals, target),
            "code": (
                "def binary_search(arr, target):\n"
                "    low, high = 0, len(arr) - 1\n"
                "    while low <= high:\n"
                "        mid = (low + high) // 2\n"
                "        print(f'low={low}, mid={mid} ({arr[mid]}), high={high}')\n"
                "        if arr[mid] == target:\n"
                "            return mid\n"
                "        elif arr[mid] < target:\n"
                "            low = mid + 1\n"
                "        else:\n"
                "            high = mid - 1\n"
                "    return -1\n\n"
                "arr = [1, 3, 5, 7, 9, 11, 13]\n"
                "print('Found at index:', binary_search(arr, 13))\n"
            ),
        }
    if re.search(r"\bbubble\s+sort\b", lower) or (
        re.search(r"\bsort(?:ing)?\b", lower)
        and re.search(r"\b(array|visual\w*|animat\w*)\b", lower)
        and not re.search(r"\b(quick|merge|heap|insertion|selection|radix|counting|tim)\s*sort\b", lower)
    ):
        vals = [9, 4, 7, 2, 11, 5]
        return {
            "id": "bubble_sort_viz",
            "title": "Bubble Sort Step-by-Step Visualizer",
            "kind": "array",
            "values": vals,
            "steps": build_bubble_sort_steps(vals),
            "code": (
                "def bubble_sort(arr):\n"
                "    a = list(arr)\n"
                "    for i in range(len(a)):\n"
                "        for j in range(0, len(a) - i - 1):\n"
                "            if a[j] > a[j + 1]:\n"
                "                a[j], a[j + 1] = a[j + 1], a[j]\n"
                "                print(f'Swap ({j},{j+1}): {a}')\n"
                "    return a\n\n"
                "print('Sorted:', bubble_sort([9, 4, 7, 2, 11, 5]))\n"
            ),
        }
    dsa_ctx = bool(
        re.search(r"\b(dsa|data\s*structure|algorithm|lifo|fifo|push|pop|enqueue|dequeue|traversal|visual\w*|animat\w*)\b", lower)
    )
    if re.search(r"\bstack\b", lower) and dsa_ctx and not re.search(r"\b(tech\s+stack|full[\s-]+stack)\b", lower):
        return {
            "id": "stack_viz",
            "title": "Stack (LIFO) Visualizer",
            "kind": "stack",
            "values": [10, 20, 30],
            "steps": [
                {"values": [10], "pointers": {"top": 0}, "message": "push(10)"},
                {"values": [10, 20], "pointers": {"top": 1}, "message": "push(20)"},
                {"values": [10, 20, 30], "pointers": {"top": 2}, "message": "push(30) — top is 30"},
                {"values": [10, 20], "pointers": {"top": 1}, "message": "pop() → returned 30"},
            ],
            "code": (
                "stack = []\nfor x in [10, 20, 30]:\n    stack.append(x)\n    print('push:', x, stack)\n"
                "print('pop:', stack.pop(), stack)\n"
            ),
        }
    if re.search(r"\bqueue\b", lower) and dsa_ctx and not re.search(r"\b(job\s+queue|message\s+queue|print\s+queue)\b", lower):
        return {
            "id": "queue_viz",
            "title": "Queue (FIFO) Visualizer",
            "kind": "queue",
            "values": [10, 20, 30],
            "steps": [
                {"values": [10], "pointers": {"front": 0, "rear": 0}, "message": "enqueue(10)"},
                {"values": [10, 20], "pointers": {"front": 0, "rear": 1}, "message": "enqueue(20)"},
                {"values": [10, 20, 30], "pointers": {"front": 0, "rear": 2}, "message": "enqueue(30)"},
                {"values": [20, 30], "pointers": {"front": 0, "rear": 1}, "message": "dequeue() → returned 10"},
            ],
            "code": (
                "from collections import deque\nq = deque()\nfor x in [10, 20, 30]:\n    q.append(x)\n    print('enqueue:', x, list(q))\n"
                "print('dequeue:', q.popleft(), list(q))\n"
            ),
        }
    if re.search(r"\blinked\s+list\b", lower):
        return {
            "id": "linked_list_viz",
            "title": "Linked List Traversal Visualizer",
            "kind": "linked_list",
            "values": [4, 8, 15, 16, 23],
            "steps": [
                {"values": [4, 8, 15, 16, 23], "pointers": {"curr": 0}, "message": "curr at head (4)"},
                {"values": [4, 8, 15, 16, 23], "pointers": {"curr": 1}, "message": "curr = curr.next → 8"},
                {"values": [4, 8, 15, 16, 23], "pointers": {"curr": 2}, "message": "curr = curr.next → 15"},
                {"values": [4, 8, 15, 16, 23], "pointers": {"curr": 3}, "message": "curr = curr.next → 16"},
                {"values": [4, 8, 15, 16, 23], "pointers": {"curr": 4}, "found": 4, "message": "Reached tail (23) → next is None"},
            ],
            "code": (
                "vals = [4, 8, 15, 16, 23]\nprint(' -> '.join(str(v) for v in vals) + ' -> None')\n"
            ),
        }
    if re.search(r"\b(bst|binary\s+search\s+tree|binary\s+tree\s+search)\b", lower):
        vals = [15, 10, 20, 8, 12, 17, 25]
        return {
            "id": "bst_viz",
            "title": "Binary Search Tree (BST) Search Visualizer",
            "kind": "tree",
            "values": vals,
            "target": 12,
            "steps": [
                {"values": vals, "pointers": {"curr": 0}, "message": "Start at root (15): 12 < 15 → go left"},
                {"values": vals, "pointers": {"curr": 1}, "message": "At node (10): 12 > 10 → go right"},
                {"values": vals, "pointers": {"curr": 4}, "found": 4, "message": "At node (12) == target 12 — FOUND!"},
            ],
            "code": (
                "def search(node, target):\n"
                "    if not node or node[0] == target: return node\n"
                "    return search(node[1] if target < node[0] else node[2], target)\n"
                "bst = (15, (10, (8, None, None), (12, None, None)), (20, (17, None, None), (25, None, None)))\n"
                "print('Found:', search(bst, 12)[0])\n"
            ),
        }
    return None
