#!/usr/bin/env python3
"""MiniRISC assembler — matcher minirisc-isa.md.

  - Skrevet af/med AI (deepseek så vidt jeg husker)

Understøtter:
  - Alle 23 instruktioner fra specifikationen
  - Labels (absolutte adresser)
  - .word <udtryk>[, <udtryk>...]
  - .space <konstant-udtryk>  (må ikke referere til labels)
  - Fuld udtryks-parser: + - * / % & | ^ ~ << >> ( ) og $ (PC)
  - Funktioner: lo(x), hi(x), low8(x), high8(x)
  - Dedikeret operand-parser for ld/st: (a+b) og (a+i)
  - To-faset evaluering: labels må bruges før deres definition
  - Fejlmeddelelser med linjenummer
"""

import re
import sys

# ------------------------------------------------------------------
# ISA-definition
# ------------------------------------------------------------------

ENCEL = {
    0x0: 'add', 0x1: 'sub', 0x2: 'and', 0x3: 'or',
    0x4: 'xor', 0x5: 'sl',  0x6: 'asr', 0x7: 'lsr',
    0x8: 'ld',  0x9: 'st',
}

TOCEL = {
    0x0: 'add', 0x1: 'sub', 0x2: 'and', 0x3: 'or',
    0x4: 'xor', 0x5: 'sl',  0x6: 'asr', 0x7: 'lsr',
    0x8: 'ld',  0x9: 'st',  0xA: 'jmp',
}

CONDS = {'eq': 0, 'ne': 1, 'lt': 2, 'gte': 3, 'ltu': 4, 'gteu': 5}

REG_RE = re.compile(r'^r(\d+)$', re.IGNORECASE)

# ------------------------------------------------------------------
# Fejltype med linjenummer
# ------------------------------------------------------------------

class AsmFejl(Exception):
    def __init__(self, linje_nr, besked):
        self.linje_nr = linje_nr
        self.besked = besked
        super().__init__(f"linje {linje_nr}: {besked}" if linje_nr else besked)

# ==================================================================
# UDTRUKS-PARSER
# ==================================================================

TOKEN_RE = re.compile(r'''
    (?P<tal>0[xX][0-9A-Fa-f]+|0[bB][01]+|\d+)
  | (?P<label>[A-Za-z_]\w*)
  | (?P<pc>\$)
  | (?P<op><<|>>|[-+*/%&|^~()])
''', re.VERBOSE)

FUNKTIONER = {
    'lo':    lambda x: x & 0xFFFF,
    'hi':    lambda x: (x >> 16) & 0xFFFF,
    'low8':  lambda x: x & 0xFF,
    'high8': lambda x: (x >> 8) & 0xFF,
}

def tokenisér(tekst, linje_nr):
    tokens = []
    pos = 0
    tekst = tekst.strip()
    while pos < len(tekst):
        while pos < len(tekst) and tekst[pos].isspace():
            pos += 1
        if pos >= len(tekst):
            break
        m = TOKEN_RE.match(tekst, pos)
        if not m:
            raise AsmFejl(linje_nr, f"uventet tegn '{tekst[pos]}' i udtryk: '{tekst}'")
        pos = m.end()
        if m.lastgroup == 'tal':
            s = m.group()
            if s.lower().startswith('0x'):
                tokens.append(('tal', int(s, 16)))
            elif s.lower().startswith('0b'):
                tokens.append(('tal', int(s, 2)))
            else:
                tokens.append(('tal', int(s, 10)))
        elif m.lastgroup == 'label':
            tokens.append(('label', m.group()))
        elif m.lastgroup == 'pc':
            tokens.append(('pc', None))
        else:
            tokens.append(('op', m.group()))
    return tokens

class _Parser:
    def __init__(self, tokens, labels, pc, linje_nr):
        self.tokens = tokens
        self.i = 0
        self.labels = labels
        self.pc = pc
        self.linje_nr = linje_nr

    def kig(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else (None, None)

    def næste(self):
        tok = self.kig()
        self.i += 1
        return tok

    def forvent(self, værdi):
        typ, val = self.næste()
        if typ != 'op' or val != værdi:
            raise AsmFejl(self.linje_nr,
                f"forventede '{værdi}', fik '{val}' i udtryk")
        return val

    def udtryk(self): return self.bit_or()

    def bit_or(self):
        v = self.bit_xor()
        while self.kig() == ('op', '|'):
            self.næste(); v |= self.bit_xor()
        return v

    def bit_xor(self):
        v = self.bit_and()
        while self.kig() == ('op', '^'):
            self.næste(); v ^= self.bit_and()
        return v

    def bit_and(self):
        v = self.skift()
        while self.kig() == ('op', '&'):
            self.næste(); v &= self.skift()
        return v

    def skift(self):
        v = self.sum()
        while self.kig()[0] == 'op' and self.kig()[1] in ('<<', '>>'):
            op = self.næste()[1]
            h = self.sum()
            if op == '<<': v <<= h
            else:          v >>= h
        return v

    def sum(self):
        v = self.prod()
        while self.kig()[0] == 'op' and self.kig()[1] in ('+', '-'):
            op = self.næste()[1]
            h = self.prod()
            v = v + h if op == '+' else v - h
        return v

    def prod(self):
        v = self.unær()
        while self.kig()[0] == 'op' and self.kig()[1] in ('*', '/', '%'):
            op = self.næste()[1]
            h = self.unær()
            if h == 0:
                raise AsmFejl(self.linje_nr, "division med nul i udtryk")
            if op == '*': v *= h
            elif op == '/':
                v = int(v / h) if (v < 0) ^ (h < 0) else v // h
            else:
                v = v - h * int(v / h)
        return v

    def unær(self):
        typ, val = self.kig()
        if typ == 'op' and val in ('-', '+', '~'):
            self.næste()
            x = self.unær()
            return -x if val == '-' else x if val == '+' else ~x
        return self.primær()

    def primær(self):
        typ, val = self.næste()
        if typ == 'tal': return val
        if typ == 'pc':  return self.pc
        if typ == 'label':
            if self.kig() == ('op', '('):
                if val not in FUNKTIONER:
                    raise AsmFejl(self.linje_nr,
                        f"ukendt funktion '{val}' (kendte: {', '.join(FUNKTIONER)})")
                self.forvent('(')
                arg = self.udtryk()
                self.forvent(')')
                return FUNKTIONER[val](arg)
            if val not in self.labels:
                raise AsmFejl(self.linje_nr,
                    f"ukendt label '{val}' i udtryk")
            return self.labels[val]
        if typ == 'op' and val == '(':
            v = self.udtryk()
            self.forvent(')')
            return v
        raise AsmFejl(self.linje_nr, f"uventet token '{val}' i udtryk")

def evaluér_udtryk(tekst, labels, pc, linje_nr):
    tokens = tokenisér(tekst, linje_nr)
    if not tokens:
        raise AsmFejl(linje_nr, "tomt udtryk")
    p = _Parser(tokens, labels, pc, linje_nr)
    v = p.udtryk()
    if p.i != len(p.tokens):
        raise AsmFejl(linje_nr, f"uventet rest i udtryk: '{tekst}'")
    return v

def valider_udtryk(tekst, linje_nr):
    """Syntaks-tjek af udtryk uden at kræve at labels findes.

    Bruges i første gennemløb. Tillader labels som blot 'ukendte' - de
    opløses i andet gennemløb, hvor label-tabellen er komplet.
    """
    tokens = tokenisér(tekst, linje_nr)
    if not tokens:
        raise AsmFejl(linje_nr, "tomt udtryk")
    # Erstat label-tokens med en pladsholder så parseren kan køre
    tokens2 = []
    for typ, val in tokens:
        if typ == 'label' and not (val in FUNKTIONER and False):
            tokens2.append(('tal', 0))   # dummy
        else:
            tokens2.append((typ, val))
    p = _Parser(tokens2, {}, 0, linje_nr)
    try:
        p.udtryk()
        if p.i != len(p.tokens):
            raise AsmFejl(linje_nr, f"uventet rest i udtryk: '{tekst}'")
    except AsmFejl:
        raise
    except Exception as e:
        raise AsmFejl(linje_nr, f"syntaksfejl i udtryk '{tekst}': {e}")

# ==================================================================
# DEDIKERET OPERAND-PARSER FOR LD/ST
# ==================================================================

LD_ST_INDS_RE = re.compile(r'^\(\s*(r\d+)\s*([+\-])\s*(.+?)\s*\)$', re.IGNORECASE)

def parse_ld_st_operand(tok, linje_nr):
    tok = tok.strip()
    m = LD_ST_INDS_RE.match(tok)
    if not m:
        raise AsmFejl(linje_nr,
            f"ld/st kræver '(reg + udtryk)' eller '(reg + reg)', fik '{tok}'")
    reg = int(m.group(1)[1:])
    if not 0 <= reg <= 15:
        raise AsmFejl(linje_nr, f"register uden for 0..15: '{m.group(1)}'")
    return reg, m.group(2), m.group(3)

def er_ld_st(mnemonic):
    return mnemonic in ('ld', 'st')

# ------------------------------------------------------------------
# Hjælpefunktioner
# ------------------------------------------------------------------

def parse_reg(tok, linje_nr):
    m = REG_RE.match(tok.strip())
    if not m:
        raise AsmFejl(linje_nr, f"ugyldigt register: '{tok}'")
    n = int(m.group(1))
    if not 0 <= n <= 15:
        raise AsmFejl(linje_nr, f"register uden for 0..15: '{tok}'")
    return n

def check16(val, hvad, linje_nr):
    if not 0 <= val <= 0xFFFF:
        raise AsmFejl(linje_nr, f"{hvad} uden for 16-bit interval: {val}")
    return val

def split_operander(rest):
    out, dybde, cur = [], 0, ''
    for ch in rest:
        if ch in '([':
            dybde += 1; cur += ch
        elif ch in ')]':
            dybde -= 1; cur += ch
        elif ch == ',' and dybde == 0:
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out

# ------------------------------------------------------------------
# Klassificering af ld/st-operander
# ------------------------------------------------------------------

def klassificér_ld_st(ops, linje_nr):
    if len(ops) != 2:
        raise AsmFejl(linje_nr,
            f"'ld'/'st' kræver 2 operander: d, (reg ± ...), fik {len(ops)}")

    _, tegn, rest = parse_ld_st_operand(ops[1], linje_nr)

    if tegn == '+' and REG_RE.match(rest):
        return 'encelle'
    if tegn == '-' and REG_RE.match(rest):
        raise AsmFejl(linje_nr,
            f"encelle ld/st bruger '+', ikke '-': '{ops[1]}'")

    return 'tocelle'

# ------------------------------------------------------------------
# Første gennemløb: labels og PC-tælling (ingen udtryks-evaluering)
# ------------------------------------------------------------------

def foerste_gennemloeb(linjer):
    labels = {}
    pc = 0
    rene = []
    for linje_nr, raw in enumerate(linjer, start=1):
        line = raw.split(';')[0].strip()
        if not line:
            continue
        while ':' in line:
            label, rest = line.split(':', 1)
            label = label.strip()
            if not re.fullmatch(r'[A-Za-z_]\w*', label):
                raise AsmFejl(linje_nr, f"ugyldigt label '{label}'")
            if label in labels:
                raise AsmFejl(linje_nr, f"duplikeret label '{label}'")
            labels[label] = pc
            line = rest.strip()
            if not line:
                break
        if not line:
            continue

        parts = line.split(None, 1)
        mnemonic = parts[0].lower()
        operand_streng = parts[1] if len(parts) > 1 else ''
        ops = split_operander(operand_streng)

        if mnemonic == '.word':
            if not ops:
                raise AsmFejl(linje_nr, "'.word' kræver mindst ét argument")
            for o in ops:
                valider_udtryk(o, linje_nr)
            laengde = len(ops)
        elif mnemonic == '.space':
            if len(ops) != 1:
                raise AsmFejl(linje_nr, "'.space' kræver præcis ét argument")
            # .space skal være konstant: labels må ikke indgå
            tokens = tokenisér(ops[0], linje_nr)
            for typ, val in tokens:
                if typ == 'label':
                    raise AsmFejl(linje_nr,
                        f"'.space' kræver et konstant udtryk (label '{val}' ikke tilladt)")
            n = evaluér_udtryk(ops[0], {}, pc, linje_nr)
            if not 0 <= n <= 0x10000:
                raise AsmFejl(linje_nr, f"'.space' størrelse ugyldig: {n}")
            laengde = n
        elif mnemonic == 'sys':
            laengde = 1
        elif mnemonic == 'jcc':
            laengde = 2
            if len(ops) == 4:
                valider_udtryk(ops[3], linje_nr)
        elif er_ld_st(mnemonic):
            form = klassificér_ld_st(ops, linje_nr)
            laengde = 1 if form == 'encelle' else 2
            if form == 'tocelle':
                _, _, rest = parse_ld_st_operand(ops[1], linje_nr)
                valider_udtryk(rest, linje_nr)
        elif mnemonic in ENCEL.values() or mnemonic in TOCEL.values():
            if len(ops) == 3 and all(REG_RE.match(o) for o in ops):
                laengde = 1
            elif len(ops) == 3:
                valider_udtryk(ops[2], linje_nr)
                laengde = 2
            else:
                raise AsmFejl(linje_nr,
                    f"'{mnemonic}' kræver 3 operander, fik {len(ops)}")
        else:
            raise AsmFejl(linje_nr, f"ukendt instruktion '{mnemonic}'")

        rene.append((pc, linje_nr, mnemonic, ops, raw, laengde))
        pc += laengde
        if pc > 0x10000:
            raise AsmFejl(linje_nr, "programmet overskrider 65536 ord")

    for navn, addr in labels.items():
        if not 0 <= addr <= 0xFFFF:
            raise AsmFejl(None, f"label '{navn}' peger uden for 0..65535")
    return labels, rene

# ------------------------------------------------------------------
# Andet gennemløb: kod generering med komplet label-tabel
# ------------------------------------------------------------------

def kod_encelle(mnemonic, ops, linje_nr):
    d, a, b = (parse_reg(o, linje_nr) for o in ops)
    opcode = next(k for k, v in ENCEL.items() if v == mnemonic)
    return [(opcode << 12) | (d << 8) | (a << 4) | b]

def kod_tocelle(mnemonic, ops, labels, linje_nr, pc):
    d = parse_reg(ops[0], linje_nr)
    a = parse_reg(ops[1], linje_nr)
    subop = next(k for k, v in TOCEL.items() if v == mnemonic)
    imm = evaluér_udtryk(ops[2], labels, pc, linje_nr)
    check16(imm & 0xFFFF, "immediate", linje_nr)
    return [(0xF << 12) | (d << 8) | (a << 4) | subop, imm & 0xFFFF]

def kod_ld_st(mnemonic, ops, labels, linje_nr, pc, form):
    d = parse_reg(ops[0], linje_nr)
    a, tegn, rest = parse_ld_st_operand(ops[1], linje_nr)
    subop = 0x8 if mnemonic == 'ld' else 0x9

    if form == 'encelle':
        b = parse_reg(rest, linje_nr)
        return [(subop << 12) | (d << 8) | (a << 4) | b]

    if tegn == '-':
        i = -evaluér_udtryk(rest, labels, pc, linje_nr)
    else:
        i = evaluér_udtryk(rest, labels, pc, linje_nr)
    check16(i & 0xFFFF, "ld/st-immediate", linje_nr)
    return [(0xF << 12) | (d << 8) | (a << 4) | subop, i & 0xFFFF]

def kod_jcc(ops, labels, linje_nr, pc):
    cond_tok = ops[0].lower()
    if cond_tok not in CONDS:
        raise AsmFejl(linje_nr,
            f"ukendt betingelse '{ops[0]}'. Gyldige: {', '.join(CONDS)}")
    c = CONDS[cond_tok]
    a = parse_reg(ops[1], linje_nr)
    b = parse_reg(ops[2], linje_nr)
    target = evaluér_udtryk(ops[3], labels, pc, linje_nr)
    check16(target, "jcc-target", linje_nr)
    return [(0xE << 12) | (c << 8) | (a << 4) | b, target]

def kod_word(ops, labels, linje_nr, pc):
    out = []
    for o in ops:
        v = evaluér_udtryk(o, labels, pc, linje_nr)
        check16(v, "'.word'-værdi", linje_nr)
        out.append(v)
    return out

def assembler(kilde):
    labels, rene = foerste_gennemloeb(kilde.splitlines())
    print(labels)
    ord_ud = []
    for pc, linje_nr, mnemonic, ops, raw, laengde in rene:
        if mnemonic == '.word':
            ord_ud.extend(kod_word(ops, labels, linje_nr, pc))
        elif mnemonic == '.space':
            n = evaluér_udtryk(ops[0], {}, pc, linje_nr)
            ord_ud.extend([0] * n)
        elif mnemonic == 'sys':
            if ops:
                raise AsmFejl(linje_nr, f"'sys' tager ingen operander, fik: {ops}")
            ord_ud.append(0xA000)
        elif mnemonic == 'jcc':
            if len(ops) != 4:
                raise AsmFejl(linje_nr,
                    f"'jcc' kræver 4 operander: cond, ra, rb, target")
            ord_ud.extend(kod_jcc(ops, labels, linje_nr, pc))
        elif er_ld_st(mnemonic):
            form = klassificér_ld_st(ops, linje_nr)
            ord_ud.extend(kod_ld_st(mnemonic, ops, labels, linje_nr, pc, form))
        elif laengde == 1:
            if len(ops) != 3:
                raise AsmFejl(linje_nr, f"'{mnemonic}' kræver 3 operander")
            ord_ud.extend(kod_encelle(mnemonic, ops, linje_nr))
        else:
            if len(ops) != 3:
                raise AsmFejl(linje_nr, f"'{mnemonic}' kræver 3 operander")
            ord_ud.extend(kod_tocelle(mnemonic, ops, labels, linje_nr, pc))
    return ord_ud

def til_hex(ord_ud):
    return '\n'.join(f"{w:04X}" for w in ord_ud)

def til_mem(ord_ud):
    index = 0
    ret = []
    for w in ord_ud:
        ret.append(format(f"    Mem[{index}] = 0x{w:04X};"))
        index += 1
    return '\n'.join(ret)

# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------

if __name__ == '__main__':
    if len(sys.argv) != 2:
        print("Brug: python3 assembler.py <fil.s>", file=sys.stderr)
        sys.exit(1)
    try:
        with open(sys.argv[1]) as f:
            kilde = f.read()
        ord_ud = assembler(kilde)
    except AsmFejl as e:
        print(f"Fejl: {e}", file=sys.stderr)
        sys.exit(1)
    except OSError as e:
        print(f"Fejl: {e}", file=sys.stderr)
        sys.exit(1)
    print(til_mem(ord_ud))
