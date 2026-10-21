import re, os
SYM = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"

def tokenize(s):
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in " \t\r\n":
            i += 1
        elif c in "()":
            yield c
            i += 1
        elif c == '"':
            j = i + 1
            while s[j] != '"':
                if s[j] == "\\":
                    j += 1
                j += 1
            yield s[i:j + 1]
            i = j + 1
        else:
            j = i
            while j < n and s[j] not in " \t\r\n()":
                j += 1
            yield s[i:j]
            i = j

def parse(s):
    stack = [[]]
    for t in tokenize(s):
        if t == "(":
            stack.append([])
        elif t == ")":
            x = stack.pop()
            stack[-1].append(x)
        else:
            stack[-1].append(t)
    return stack[0][0]

_cache = {}
def load(lib):
    if lib not in _cache:
        tree = parse(open(os.path.join(SYM, lib + ".kicad_sym")).read())
        d = {}
        for e in tree:
            if isinstance(e, list) and e and e[0] == "symbol":
                d[e[1].strip('"')] = e
        _cache[lib] = d
    return _cache[lib]

def names(lib):
    return list(load(lib).keys())

def get(lib, name):
    """Return symbol s-expr with extends resolved (flattened)."""
    sym = load(lib)[name]
    for e in sym:
        if isinstance(e, list) and e and e[0] == "extends":
            bname = e[1].strip('"')
            base = get(lib, bname)
            merged = ["symbol", '"%s"' % name]
            props = {}
            for x in base[2:]:
                if isinstance(x, list) and x[0] == "property":
                    props[x[1]] = x
            for x in sym[2:]:
                if isinstance(x, list) and x[0] == "property":
                    props[x[1]] = x
            for x in base[2:]:
                if isinstance(x, list) and x[0] == "symbol":
                    sub = x[1].strip('"')
                    nx = list(x)
                    nx[1] = '"%s%s"' % (name, sub[len(bname):])
                    merged.append(nx)
                elif isinstance(x, list) and x[0] in ("property", "extends"):
                    continue
                else:
                    merged.append(x)
            merged.extend(props.values())
            return merged
    return sym

def pins(sym):
    out = []
    def walk(x):
        for e in x:
            if isinstance(e, list):
                if e and e[0] == "pin":
                    d = {"type": e[1], "style": e[2]}
                    for k in e[3:]:
                        if isinstance(k, list):
                            if k[0] == "at":
                                d["x"], d["y"], d["rot"] = float(k[1]), float(k[2]), float(k[3])
                            elif k[0] == "name":
                                d["name"] = k[1].strip('"')
                            elif k[0] == "number":
                                d["num"] = k[1].strip('"')
                            elif k[0] == "length":
                                d["len"] = float(k[1])
                    out.append(d)
                else:
                    walk(e)
    walk(sym)
    return out

def dump(sym, indent=0):
    pad = "\t" * indent
    if not isinstance(sym, list):
        return pad + sym
    simple = all(not isinstance(e, list) for e in sym)
    if simple:
        return pad + "(" + " ".join(sym) + ")"
    head = []
    i = 0
    while i < len(sym) and not isinstance(sym[i], list):
        head.append(sym[i])
        i += 1
    lines = [pad + "(" + " ".join(head)]
    for e in sym[i:]:
        if isinstance(e, list):
            lines.append(dump(e, indent + 1))
        else:
            lines.append(pad + "\t" + e)
    lines.append(pad + ")")
    return "\n".join(lines)
