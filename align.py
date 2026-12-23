"""Local pairwise protein comparison. See README.md for examples."""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
import numpy as np

import Bio
from Bio import Align, AlignIO
from Bio.Align import substitution_matrices
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

B62 = substitution_matrices.load("BLOSUM62")
AA = "ACDEFGHIKLMNPQRSTVWY"


def parse_fasta_text(text, source="<input>"):
    rows = [s.strip() for s in text.lstrip("\ufeff").splitlines() if s.strip()]
    if not rows or not rows[0].startswith(">") or not rows[0][1:].strip():
        raise ValueError(f"{source}: missing FASTA header")
    if any(s.startswith(">") for s in rows[1:]):
        raise ValueError(f"{source}: expected one protein per file")
    seq = "".join("".join(rows[1:]).split()).upper()
    if not seq or set(seq) - set(AA):
        raise ValueError(f"{source}: expected ungapped protein, 20 standard amino acids only")
    if set(seq) <= set("ACGT"):
        raise ValueError(f"{source}: sequence looks like DNA")
    return rows[0][1:].split()[0], seq


def read_fasta(path):
    return parse_fasta_text(path.read_text(encoding="utf-8-sig"), source=path)


def validate(pair, originals):
    a, b = pair
    if len(a) != len(b) or any(x == y == "-" for x, y in zip(a, b)):
        raise ValueError("Invalid alignment columns")
    if tuple(s.replace("-", "") for s in pair) != originals:
        raise ValueError("Alignment does not recover the input proteins in order")
    return a, b


def snapgene(path, originals):
    """Conservative reader for the raw single-alignment layout seen in 6.0.2."""
    data = path.read_bytes()
    if data[5:13] != b"SnapGene" or data[19:20] != b"\x18":
        raise ValueError("Unsupported SnapGene format. Export aligned FASTA instead.")
    meta = json.loads(data[24:24+int.from_bytes(data[20:24], "big")])
    tools = meta["aligners"]
    if len(tools) != 1 or len(meta["alignments"]) != 1 or "Needleman-Wunsch" not in tools[0]["name"]:
        raise ValueError("Save a single global alignment")
    options = tools[0]["options"]
    if (options.get("-m"), options.get("-o"), options.get("-e")) != ("BLOSUM62", "10", "1"):
        raise ValueError("Use BLOSUM62, gap open 10 and extension 1")
    if min(map(len, originals)) < 40 or originals[0] == originals[1]:
        raise ValueError("For short or identical sequences use --aligned instead")
    runs = [s.decode() for s in re.findall(rb"[A-Z-]{40,}", data)]
    if len(runs) != 4 or tuple(runs[:2]) != originals:
        raise ValueError("Unexpected binary layout. Use --aligned instead.")
    return validate((runs[3], runs[2]), originals)


def muscle(exe, originals):
    exe = Path(exe).resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "in.fa"
        f.write_text(">A\n%s\n>B\n%s\n" % originals, encoding="ascii")
        run = subprocess.run([str(exe), "-in", "in.fa", "-out", "out.aln",
                              "-seqtype", "protein", "-clwstrict"], cwd=tmp,
                             capture_output=True, timeout=300)
        if run.returncode:
            raise ValueError("MUSCLE 3 failed. Check the executable and version.")
        aln = AlignIO.read(Path(tmp)/"out.aln", "clustal")
        if len(aln) != 2 or {r.id for r in aln} != {"A", "B"}:
            raise ValueError("Unexpected MUSCLE identifiers")
        seqs = {r.id: str(r.seq).upper() for r in aln}
        version = re.search(rb"MUSCLE v([\w.]+)", run.stdout + run.stderr)
        return validate((seqs["A"], seqs["B"]), originals), (
            version[1].decode() if version else "version unknown")


def analyze(pair, sites):
    a, b = pair
    marks = "".join("-" if "-" in (x, y) else "=" if x == y else "+"
                    if B62[x, y] > 0 else "." for x, y in zip(a, b))
    n = len(a)
    same, gaps = marks.count("="), marks.count("-")
    paired = n - gaps
    if not paired:
        raise ValueError("No aligned residues")
    cols = [i for i, x in enumerate(a) if x != "-"]
    mapped = {}
    for k in sites:
        if not 1 <= k <= len(cols):
            raise ValueError(f"Site {k} is outside A")
        i = cols[k-1]
        mapped[a[i]+str(k)] = dict(column=i+1, B=None if b[i] == "-" else
                                   b[i]+str(len(b[:i+1].replace("-", ""))))
    run = max(re.finditer("=+", marks), key=lambda m: len(m[0]), default=None)
    return dict(columns=n, identical=same, positive=same+marks.count("+"), gaps=gaps,
                identity=same/n, similarity=(same+marks.count("+"))/n, gap_fraction=gaps/n,
                ungapped_identity=same/paired, coverage=[paired/len(s.replace("-", "")) for s in pair],
                longest_match=None if not run else dict(start_column=run.start()+1,
                    end_column=run.end(), sequence=a[run.start():run.end()]), sites=mapped)


def permutation(aligner, originals, repeats, seed, return_scores=False):
    a, b = originals
    score = aligner.score(a, b)
    rng = np.random.Generator(np.random.PCG64(seed))
    letters = list(b)
    null = []
    for _ in range(repeats):
        shuffled = rng.permutation(letters)
        null.append(float(aligner.score(a, "".join(shuffled))))
    hits = sum(x >= score for x in null)
    summary = dict(seed=seed, rng="NumPy PCG64", repeats=repeats, score=float(score),
                   maximum=max(null), hits=hits, empirical_p=(hits+1)/(repeats+1))
    return (summary, null) if return_scores else summary


def detect_chinese_font():
    candidates = [
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ]
    for candidate in candidates:
        p = Path(candidate)
        if not p.is_file():
            continue
        try:
            kwargs = {"subfontIndex": 0} if p.suffix.lower() == ".ttc" else {}
            TTFont("_probe_zh", str(p), **kwargs)
            return p
        except Exception:
            continue
    return None


def render(path, meta, pairs, font, note):
    if font:
        font_path = Path(font)
        kwargs = {"subfontIndex": 0} if font_path.suffix.lower() == ".ttc" else {}
        pdfmetrics.registerFont(TTFont("ZH", str(font_path), **kwargs))
        zh = "ZH"
    else:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        zh = "STSong-Light"
    c = Canvas(str(path), pagesize=(595, 842))
    c.setTitle("蛋白质双序列比对")
    ink, blue, teal = "#162F49", "#1557AC", "#08766F"

    def text(x, y, msg, size=10, color=ink, face=zh):
        c.setFont(face, size)
        c.setFillColor(HexColor(color))
        c.drawString(x, 842-y, msg)

    def box(x, y, w, h, color):
        c.setFillColor(HexColor(color))
        c.rect(x, 842-y-h, w, h, fill=1, stroke=0)

    def heading(title, sub):
        box(36, 30, 24, 4, blue)
        text(36, 68, title, 20)
        text(36, 93, sub, 10, teal)
        text(530, 814, str(c.getPageNumber()), 10, blue, "Helvetica")

    heading("蛋白质序列比对与亲缘性分析", "全长比对    /    原序列编号从 1 开始")
    for i, (name, length) in enumerate(zip(meta["names"], meta["lengths"])):
        label = name if len(name) <= 33 else name[:30]+"..."
        text(36, 130+21*i, f"{'AB'[i]}    {label}    ({length} aa)", 11)
    box(36, 176, 523, 27, "#EDF4FA")
    for x, title in zip([44, 194, 259, 366, 474], ["方法", "列数", "一致性", "相似性", "空位"]):
        text(x, 194, title)
    for j, (method, s) in enumerate(meta["stats"].items()):
        y = 227 + 36*j
        text(44, y, method, 10, blue, "Helvetica-Bold")
        text(194, y, str(s["columns"]))
        for x, key, count in [(259,"identity","identical"), (366,"similarity","positive"),
                               (474,"gap_fraction","gaps")]:
            text(x, y, f"{s[count]} ({s[key]:.2%})", 9.5)
    text(36, 300, "分母为全部比对列。相似性统计 BLOSUM62 正分残基对，包含完全相同的残基。")
    text(36, 338, "比对范围与连续匹配", 14, blue)
    for j, (method, s) in enumerate(meta["stats"].items()):
        u, v = s["coverage"]
        hit = s["longest_match"]
        msg = f"第 {hit['start_column']} 至 {hit['end_column']} 列" if hit else "无"
        text(36, 365+j*25, f"{method}    覆盖率 A {u:.2%}，B {v:.2%}。最长连续相同区段（首段）为{msg}。", 9.5)
    text(36, 437, "全局比对与随机对照", 14, blue)
    text(36, 462, "全局比对采用 BLOSUM62，空位开启罚分 10，延伸罚分 1。")
    p = meta.get("permutation")
    if p:
        text(36, 485, f"固定 A，打乱 B 的顺序并重新比对 {p['repeats']} 次。原始得分 {p['score']:g}，随机最高分 {p['maximum']:g}。")
        text(36, 508, f"达到或超过原始得分的对照有 {p['hits']} 次。校正后经验 P 值为 {p['empirical_p']:.4g}，随机种子为 {p['seed']}。")
    else:
        text(36, 485, "未进行随机对照。")
    text(36, 552, "结果解读", 14, blue)
    y = 579
    for para in [note, "两条序列无法单独确定最近亲关系或底物特异性。解读时还需考虑重复序列、低复杂度区段及结构域范围。"]:
        row = ""
        for char in para:
            if pdfmetrics.stringWidth(row+char, zh, 10.5) > 510 or char == "\n":
                text(36, y, row, 10.5)
                y += 18
                row = ""
            if char != "\n":
                row += char
        if row:
            text(36, y, row, 10.5)
            y += 22
    text(36, 780, "详细残基映射、输入标识与软件版本见同目录下的 results.json。", 9, teal)
    c.showPage()
    for method, pair in pairs.items():
        s = meta["stats"][method]
        selected = {v["column"]-1: key for key,v in s["sites"].items()}
        n = len(pair[0])
        for first in range(0, n, 420):
            heading(method, f"比对列 {first+1} 至 {min(first+420,n)}    /    一致性 {s['identity']:.2%}    /    相似性 {s['similarity']:.2%}")
            for k, (color, label) in enumerate([("#FFE478","相同"),("#BFEAE5","相似替换"),
                                              ("#E0E8F0","空位"),(blue,"蓝线标记所选位点")]):
                box(36+118*k,115,11,9,color)
                text(52+118*k,123,label,9)
            for j, start in enumerate(range(first,min(first+420,n),60)):
                y = 165+j*89
                end = min(n, start+60)
                last_label = -100
                for i in range(start,end):
                    x = 88+(i-start)*7.5
                    if (i-start)%10 == 0:
                        text(x,y,str(i+1),8,teal,"Courier")
                    u,v = (seq[i] for seq in pair)
                    shade = "#E0E8F0" if "-" in (u,v) else "#FFE478" if u==v else "#BFEAE5" if B62[u,v]>0 else None
                    if shade:
                        box(x,y+8,7.5,34,shade)
                    if i in selected:
                        box(x,y+43,7.5,2,blue)
                        if x-last_label > 35:
                            text(x-5,y+56,selected[i],8,blue,"Courier-Bold")
                            last_label = x
                    for r, char in enumerate((u,v)):
                        text(x+0.5,y+20+r*17,char,10.7,ink,"Courier-Bold")
                for r, seq in enumerate(pair):
                    count = len(seq[:start].replace("-",""))
                    size = len(seq[start:end].replace("-",""))
                    yy = y+20+r*17
                    text(36, yy, "AB"[r], 11, (blue,teal)[r], "Helvetica-Bold")
                    if size:
                        text(50, yy, str(count+1), 9)
                        text(542, yy, str(count+size), 9)
            text(36, 797, "上方为比对列编号。两侧为原始残基编号，整行均为空位时不标号。", 9, teal)
            c.showPage()
    c.save()


def run_alignment(input_a, input_b, out_dir, *, muscle_exe=None, praln=None, aligned=None,
                  sites=(), shuffle=999, seed=103, font=None, note="", return_null_scores=False):
    if min(seed, shuffle) < 0 or len(note) > 260 or len(note.splitlines()) > 3:
        raise ValueError("Use a nonnegative shuffle count and at most 260 characters / 3 lines for the note")
    out_dir = Path(out_dir)
    if out_dir.exists():
        raise ValueError("Choose a new output directory")
    if praln and aligned:
        raise ValueError("Cannot specify both praln and aligned")

    def _load(item):
        return read_fasta(Path(item)) if isinstance(item, (str, Path)) else item

    names, seqs = zip(_load(input_a), _load(input_b))
    nw = Align.PairwiseAligner(mode="global")
    nw.substitution_matrix = B62
    nw.open_gap_score, nw.extend_gap_score = -10, -1
    pairs = {}
    meta = dict(names=list(names), lengths=list(map(len, seqs)), biopython=Bio.__version__,
                numpy=np.__version__, global_scoring=dict(matrix="BLOSUM62", open=10, extend=1))
    if muscle_exe:
        pairs["MUSCLE"], meta["muscle"] = muscle(muscle_exe, seqs)
    if praln:
        pairs["SnapGene NW"] = snapgene(Path(praln), seqs)
    elif aligned:
        rows = AlignIO.read(Path(aligned), "fasta")
        pairs["Imported global"] = validate(tuple(str(r.seq).upper() for r in rows), seqs)
    else:
        aln = nw.align(*seqs)[0]
        pairs["Biopython global"] = validate((aln[0], aln[1]), seqs)
    global_pair = list(pairs.values())[-1]
    score = sum(B62[x, y] for x, y in zip(*global_pair) if "-" not in (x, y))
    score -= sum(9 + len(g) for row in global_pair for g in re.findall("-+", row))
    if score != nw.score(*seqs):
        raise ValueError("Imported score differs from the requested global optimum")
    meta["global_score"] = float(score)
    meta["stats"] = {name: analyze(pair, sites) for name, pair in pairs.items()}
    null_scores = []
    if shuffle:
        perm = permutation(nw, seqs, shuffle, seed, return_scores=return_null_scores)
        if return_null_scores:
            meta["permutation"], null_scores = perm
        else:
            meta["permutation"] = perm
    meta["interpretation"] = note
    out_dir.mkdir(parents=True, exist_ok=False)
    for name, pair in pairs.items():
        rows = [SeqRecord(Seq(seq), id=k, description="") for k, seq in zip("AB", pair)]
        target = out_dir / ("muscle.aln" if name == "MUSCLE" else "global.aln")
        AlignIO.write(Align.MultipleSeqAlignment(rows), target, "clustal")
        check = AlignIO.read(target, "clustal")
        if tuple(str(r.seq) for r in check) != pair:
            raise ValueError("Clustal round-trip failed")
    if praln:
        shutil.copyfile(praln, out_dir / "global.praln")
    (out_dir / "results.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    render(out_dir / "report.pdf", meta, pairs, font, note)
    if return_null_scores:
        return meta, pairs, null_scores
    return meta, pairs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inputs", type=Path, nargs=2)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--muscle", type=Path, help="MUSCLE 3 executable")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--praln", type=Path, help="SnapGene 6.0.2 global pair")
    g.add_argument("--aligned", type=Path, help="global aligned FASTA in input order, same scoring")
    ap.add_argument("--sites", nargs="+", type=int, default=[])
    ap.add_argument("--shuffle", type=int, default=999)
    ap.add_argument("--seed", type=int, default=103)
    ap.add_argument("--font", type=Path)
    ap.add_argument("--note", default="", help="Short reviewed interpretation for PDF")
    a = ap.parse_args()
    if min(a.seed, a.shuffle) < 0 or len(a.note) > 260 or len(a.note.splitlines()) > 3:
        ap.error("Use a nonnegative shuffle count and at most 260 characters / 3 lines for the note")
    if a.out.exists():
        ap.error("Choose a new output directory")
    meta, _ = run_alignment(
        a.inputs[0], a.inputs[1], a.out,
        muscle_exe=a.muscle, praln=a.praln, aligned=a.aligned,
        sites=a.sites, shuffle=a.shuffle, seed=a.seed, font=a.font, note=a.note,
    )
    print(json.dumps(meta["stats"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
