"""YAML reading where only true/false are booleans, so that keys such as ``on:`` stay text, and edits of
the model file text that keep its comments, key order and style."""
import json
import re

import yaml


class Loader(yaml.SafeLoader):
    pass


Loader.yaml_implicit_resolvers = {k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
                                  for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}
Loader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
                             list("tTfF"))


def load(text):
    return yaml.load(text, Loader=Loader)


# ---- comment-keeping edits of the file text
# Reading stays with load(). For writing, ruamel.yaml takes the file apart with every plain value kept as the
# text it was, so that numbers, units and true/false come back out exactly as they were written.
_MISSING = object()
_rt_resolver = None


def _number(v):
    """A number or flag as load() reads it back (a float needs its dot)."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        t = repr(v)
        if t in ("inf", "-inf", "nan"):
            return {"inf": ".inf", "-inf": "-.inf", "nan": ".nan"}[t]
        return t if "." in t else t.replace("e", ".0e") if "e" in t else t + ".0"
    return str(v)


def _plain(s):
    """True when this text can stand without quotes, in a block or in braces, and load() gives it back unchanged."""
    if not s or s != s.strip() or "\n" in s:
        return False
    try:
        return load(f"k: {s}") == {"k": s} and load(f"[{s}]") == [s]
    except Exception:                                           # noqa: BLE001
        return False


def _clean(v):
    """Plain Python data: tuples become lists and numpy numbers become numbers."""
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v.item() if hasattr(v, "item") and not isinstance(v, (str, bytes)) else v


def _scalar(v, quoted=False):
    """The file text of one single-line value."""
    if v is None:
        return "null"
    if isinstance(v, str):
        return v if _plain(v) and not quoted else json.dumps(v, ensure_ascii=False)
    return _number(v)


def _flat(v):
    """A short value with nothing nested deeper than a list of plain values: it reads well on one line."""
    items = list(v.values()) if isinstance(v, dict) else list(v)
    inner = [y for x in items for y in (x if isinstance(x, list) else [x])]
    deep = any(isinstance(y, (dict, list)) or (isinstance(y, str) and "\n" in y) for y in inner)
    return not deep and len(str(v)) <= 100


def _node(v):
    """Round-trip data for a new value: mappings in block style, short lists of plain values in brackets."""
    from ruamel.yaml.comments import CommentedMap, CommentedSeq
    from ruamel.yaml.scalarstring import DoubleQuotedScalarString, LiteralScalarString, PlainScalarString
    if isinstance(v, dict):
        return CommentedMap((_node(k), _node(x)) for k, x in v.items())
    if isinstance(v, list):
        out = CommentedSeq(_node(x) for x in v)
        if v and not any(isinstance(x, (dict, list)) for x in v) and _flat(v):
            out.fa.set_flow_style()
        return out
    if v is None:
        return None
    if isinstance(v, str) and "\n" in v:
        return LiteralScalarString(v)
    if isinstance(v, str) and not _plain(v):
        return DoubleQuotedScalarString(v)
    return PlainScalarString(v if isinstance(v, str) else _number(v))   # ruamel then leaves the style alone


def _styled(value, old, siblings):
    """A round-trip node for a value that keeps the quotes or braces of what it replaces, or of its neighbours."""
    from ruamel.yaml.scalarstring import DoubleQuotedScalarString
    node = _node(value)
    if isinstance(value, str) and isinstance(old, DoubleQuotedScalarString) and "\n" not in value:
        return DoubleQuotedScalarString(value)                  # quoted before, quoted now
    like = [old] if old is not _MISSING else list(siblings.values() if isinstance(siblings, dict) else siblings)
    if (isinstance(node, (dict, list)) and node and like and _flat(value)
            and all(type(s) is type(node) and s.fa.flow_style() for s in like)):
        node.fa.set_flow_style()
    return node


def _key(m, k):
    """The key of a mapping that load() reads as k. Round-trip mappings hold plain keys as text."""
    if k in m:
        return k
    for c in m:
        if type(c) is str:
            try:
                got = load(c)
            except Exception:                                   # noqa: BLE001
                continue
            if got == k and type(got) is type(k):
                return c
    return k


def _child(cur, k):
    if isinstance(cur, list):
        return cur[k] if isinstance(k, int) and not isinstance(k, bool) and 0 <= k < len(cur) else _MISSING
    kk = _key(cur, k)
    return cur[kk] if kk in cur else _MISSING


def _put(cur, k, value, insert=False, after=None, before=None):
    rt = hasattr(cur, "ca")
    if isinstance(cur, list):
        if not isinstance(k, int) or isinstance(k, bool) or not 0 <= k <= len(cur):
            raise ValueError(f"there is no place {k!r} in a list of {len(cur)} items")
        old = _MISSING if insert or k == len(cur) else cur[k]
        node = _styled(value, old, cur) if rt and not hasattr(value, "ca") else value
        if old is _MISSING:
            cur.insert(k, node)
        else:
            cur[k] = node
        return
    kk = _key(cur, k)
    old = cur[kk] if kk in cur else _MISSING
    node = _styled(value, old, cur) if rt and not hasattr(value, "ca") else value
    if rt and old is _MISSING:
        kk = _node(k)
        for near, step in ((after, 1), (before, 0)):
            nk = _key(cur, near) if near is not None else None
            if nk in cur:
                return cur.insert(list(cur).index(nk) + step, kk, node)
    cur[kk] = node


def _apply(root, path, value, insert=False, after=None, before=None):
    """Write a value at a path in nested data, plain or round-trip, making missing parents. Returns the root."""
    if not isinstance(root, (dict, list)):
        raise ValueError("the file holds a single value, not a list of settings")
    cur = root
    for k, nxt in zip(path, path[1:]):
        child = _child(cur, k)
        if child is _MISSING or child is None:
            _put(cur, k, [] if isinstance(nxt, int) else {})
            child = _child(cur, k)
        elif not isinstance(child, (dict, list)):
            raise ValueError(f"'{k}' holds a single value, so nothing can be set inside it")
        cur = child
    _put(cur, path[-1], value, insert, after, before)
    return root


def _drop(root, path):
    """Delete what is at a path; False when nothing is there."""
    cur = root
    for k in path[:-1]:
        cur = _child(cur, k) if isinstance(cur, (dict, list)) else _MISSING
        if cur is _MISSING:
            return False
    if not isinstance(cur, (dict, list)) or _child(cur, path[-1]) is _MISSING:
        return False
    del cur[path[-1] if isinstance(cur, list) else _key(cur, path[-1])]
    return True


def _marks(text):
    """path -> (key node or None, value node) for every mapping key and list item, with PyYAML's positions."""
    out = {}

    def walk(node, path):
        if len(path) > 30:                                      # an alias that holds itself
            return
        if isinstance(node, yaml.MappingNode):
            for kn, vn in node.value:
                try:
                    key = loader.construct_object(kn, deep=True)
                    hash(key)
                except Exception:                               # noqa: BLE001
                    continue
                if path + (key,) not in out:
                    out[path + (key,)] = (kn, vn)
                    walk(vn, path + (key,))
        elif isinstance(node, yaml.SequenceNode):
            for i, vn in enumerate(node.value):
                out[path + (i,)] = (None, vn)
                walk(vn, path + (i,))

    loader = Loader(text)
    try:
        root = loader.get_single_node()
        if root is not None:
            out[()] = (None, root)
            walk(root, ())
    except yaml.YAMLError:
        return {}
    finally:
        loader.dispose()
    return out


def _indents(marks):
    """Indent of nested keys, indent of list items and the offset of their dash, as the file itself writes them."""
    m = s = o = None
    for path, (kn, vn) in marks.items():
        if kn is None or getattr(vn, "flow_style", True) or vn.start_mark.line == kn.start_mark.line or not vn.value:
            continue
        step = vn.start_mark.column - kn.start_mark.column
        if isinstance(vn, yaml.MappingNode) and m is None and step > 0:
            m = step
        elif isinstance(vn, yaml.SequenceNode) and s is None and step >= 0:
            first = vn.value[0].start_mark
            o, s = step, step + (first.column - vn.start_mark.column if first.line == vn.start_mark.line else 2)
    m = m or 2
    return (m, s, o) if s is not None and s >= o + 2 else (m, m + 2, m)


def _rt(text=""):
    """A ruamel.yaml reader and writer in which every plain value stays the text it is in the file."""
    global _rt_resolver
    from ruamel.yaml import YAML
    if _rt_resolver is None:
        from ruamel.yaml.resolver import VersionedResolver
        null = [("tag:yaml.org,2002:null", re.compile(r"^(?:~|null|Null|NULL|)$"))]

        class TextResolver(VersionedResolver):
            versioned_resolver = property(lambda self: {c: list(null) for c in ("~", "n", "N", "")})

        _rt_resolver = TextResolver
    y = YAML()
    y.Resolver = _rt_resolver
    y.preserve_quotes = True
    y.width = 1 << 20                                           # never re-wrap a long line
    m, s, o = _indents(_marks(text)) if text.strip() else (2, 4, 2)
    y.indent(mapping=m, sequence=s, offset=o)
    return y


def _emit(y, data):
    import io
    s = io.StringIO()
    y.dump(data, s)
    return s.getvalue()


def _reads_as(text, want):
    try:
        return load(text) == want
    except Exception:                                           # noqa: BLE001
        return False


def dump(data):
    """Model file text for plain data, written so that load() gives the same data back."""
    data = _clean(data)
    if not isinstance(data, (dict, list)):
        return "" if data is None else _scalar(data) + "\n"
    return _emit(_rt(), _node(data))


def _edit(text, path, value, insert=False, after=None, before=None):
    path, value = tuple(path), _clean(value)
    if not path:
        return dump(value)
    empty = [] if isinstance(path[0], int) else {}
    want = load(text) if text.strip() else None
    want = _apply(empty if want is None else want, path, value, insert)
    kn, vn = _marks(text).get(path, (None, None))
    single = not isinstance(value, (dict, list)) and value is not None and "\n" not in str(value)
    if (not insert and single and isinstance(vn, yaml.ScalarNode) and vn.style not in ("|", ">")
            and vn.start_mark.line == vn.end_mark.line and vn.end_mark.index > vn.start_mark.index):
        # one value for another on one line: splice it in, so every other character stays as it is
        out = text[:vn.start_mark.index] + _scalar(value, vn.style == '"') + text[vn.end_mark.index:]
        if _reads_as(out, want):
            return out
    y = _rt(text)
    data = y.load(text) if text.strip() else None
    out = _emit(y, _apply(_node(empty) if data is None else data, path, value, insert, after, before))
    if data is None and text.strip():                           # a file of comments only: keep them
        out = text.rstrip("\n") + "\n" + out
    return out if _reads_as(out, want) else dump(want)


def set_value(text, path, value):
    """The file text with one value changed or added. Comments, key order, quotes and braces elsewhere stay.
    Missing parents are made, and a list index equal to the length of the list appends."""
    return _edit(text, path, value)


def insert_value(text, path, value, after=None, before=None):
    """Like set_value, but a list index pushes the later items down, and a new key can go right after the key
    ``after`` or right before the key ``before``."""
    return _edit(text, path, value, True, after, before)


def copy_value(text, path, to, after=None):
    """The file text with a copy of what is at ``path`` added at ``to``, written the way the original is.
    ``to`` is a new key, put right after ``after`` if given, or a list index that pushes the later items down."""
    import copy
    plain, y = load(text), _rt(text)
    data = y.load(text)
    src, node = plain, data
    for k in tuple(path):
        src, node = (_child(c, k) if isinstance(c, (dict, list)) else _MISSING for c in (src, node))
        if src is _MISSING or node is _MISSING:
            raise KeyError(f"there is nothing at {path!r} to copy")
    want = _apply(plain, tuple(to), copy.deepcopy(src), True)
    out = _emit(y, _apply(data, tuple(to), copy.deepcopy(node), True, after))
    return out if _reads_as(out, want) else dump(want)


def delete_value(text, path):
    """The file text without the key or list item at a path. Text with nothing there comes back unchanged."""
    path = tuple(path)
    want = load(text) if text.strip() else None
    if not path or not _drop(want, path):
        return text
    span = line_spans(text).get(path)
    if span:                                                    # whole lines of its own: cut them out
        lines = text.splitlines(keepends=True)
        out = "".join(lines[:span[0]] + lines[span[1] + 1:])
        if _reads_as(out, want):
            return out
    y = _rt(text)
    data = y.load(text)
    _drop(data, path)
    out = _emit(y, data)
    return out if _reads_as(out, want) else dump(want)


def line_spans(text):
    """path -> (first line, last line), 0-based and inclusive, for every mapping key and list item at any depth.
    A span runs from the line of the key or item to the last line of its value. Text that cannot be read gives {}."""
    lines = text.splitlines()

    def last(node):
        if isinstance(node, yaml.ScalarNode) or node.flow_style:
            a, b = node.start_mark, node.end_mark
            end = b.line
            if end > a.line and (end >= len(lines) or not lines[end][:b.column].strip()):
                end -= 1                                        # the end mark sits at the start of what follows
            end = min(end, len(lines) - 1)
            while end > a.line and not lines[end].strip():
                end -= 1
            return end
        kids = [n for pair in node.value for n in (pair if isinstance(pair, tuple) else (pair,))]
        return max([last(n) for n in kids] + [node.start_mark.line])

    out = {}
    for path, (kn, vn) in _marks(text).items():
        if path:
            first = (kn or vn).start_mark.line
            out[path] = (first, max(first, last(vn)))
    return out
