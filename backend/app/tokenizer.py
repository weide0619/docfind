import re
from functools import lru_cache

import jieba

WORDS = re.compile(r"[\u3400-\u9fff]+|[a-zA-Z0-9]+(?:[-_/][a-zA-Z0-9]+)*")


@lru_cache(maxsize=4096)
def chinese(s):
    return list(dict.fromkeys([*jieba.cut_for_search(s), *(s[i : i + 2] for i in range(len(s) - 1))]))


def tokens(s, query=False):
    result = []
    for w in WORDS.findall(s.casefold()):
        if w[0] >= "\u3400":
            result.extend(
                chinese(w) if not query or len(w) < 2 else [w[i : i + 2] for i in range(len(w) - 1)]
            )
        elif any(c in w for c in "-_/"):
            # An alphanumeric token preserves separator identity through unicode61.
            result.append("exact" + w.encode().hex())
            if not query:
                result.extend([w, *re.split("[-_/]", w)])
        else:
            result.append(w)
            if not query and not w.isdecimal() and not w.isalpha():
                result.extend(re.findall("[a-z]+|[0-9]+", w))
    return result


def match(q):
    return " AND ".join('"' + s + '"' for s in dict.fromkeys(tokens(q, True)))
