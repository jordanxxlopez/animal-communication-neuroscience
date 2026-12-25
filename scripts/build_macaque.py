"""Rhesus macaque (version 3.3): brain atlas, recordings and photograph.

Sources (CC0 unless stated):
  NMT v2.0 symmetric template with CHARM and SARM labels, TemplateFlow tpl-NMT31Sym
  Coo calls of Fukushima et al. 2015, https://zenodo.org/records/4945428 (Dryad doi:10.5061/dryad.7f4p9)
  Call types: PrimaVoice stimulus set, https://zenodo.org/records/15297317, CC BY 4.0
  Photograph: iNaturalist observation 247886114
Run: python -I scripts/build_macaque.py
"""
import colorsys, csv, io, json, sys, urllib.request, zipfile
from pathlib import Path
import numpy as np, nibabel as nib, soundfile as sf
from PIL import Image
from scipy import ndimage
from skimage import measure
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_danionella import ROOT, D, sha, write_gz, simplify, spec_png

SID = "rhesus-macaque"; RAW = ROOT / "data/raw" / SID; T = "https://templateflow.s3.amazonaws.com/tpl-NMT31Sym/"
IMG, CH, SA = "tpl-NMT31Sym_res-1_desc-brain_T1w.nii.gz", "tpl-NMT31Sym_atlas-CHARM_scale-6_res-1_dseg.nii.gz", "tpl-NMT31Sym_atlas-SARM_scale-6_res-1_dseg.nii.gz"
MASK, CHT, SAT = "tpl-NMT31Sym_res-1_desc-brain_mask.nii.gz", "tpl-NMT31Sym_atlas-CHARM_dseg.tsv", "tpl-NMT31Sym_atlas-SARM_dseg.tsv"
FILES = {**{n: T + n for n in (IMG, CH, SA, MASK, CHT, SAT)}, "Fukushima2015.zip": "https://zenodo.org/api/records/4945428/files/Fukushima2015.zip/content",
         "primavoice.zip": "https://zenodo.org/api/records/15297317/files/Human_Macaque_Marmoset_NonVocal_Localizer.zip/content",
         "442814899.jpg": "https://inaturalist-open-data.s3.amazonaws.com/photos/442814899/original.jpg"}
CITE = "Fukushima M, Doyle AM, Mullarkey MP, Mishkin M, Averbeck BB (2015) Distributed acoustic cues for caller identity in macaque vocalization. Royal Society Open Science 2:150432. doi:10.1098/rsos.150432"

def fetch():
    RAW.mkdir(parents=True, exist_ok=True); man = []
    for n, u in FILES.items():
        if not (RAW / n).exists():
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "acn-site-builder/1.0"})) as r: (RAW / n).write_bytes(r.read())
        man.append(dict(path=f"data/raw/{SID}/{n}", url=u, bytes=(RAW / n).stat().st_size, sha256=sha(RAW / n), licence="CC BY 4.0" if n == "primavoice.zip" else "CC0 1.0"))
    json.dump(man, open(ROOT / "research/sources-2026-12-macaque.json", "w"), indent=1, ensure_ascii=False)
    return {m["path"].split("/")[-1]: m["sha256"] for m in man}

# One call per monkey, close to that monkey's median duration and pitch and not clipped. The archive mixes files at 24,414 and 44,100 Hz;
# measured pitch agrees between the two within each monkey, so the headers are sound. Files at 24,414 Hz are used throughout.
CALLS = [("AL", 913, "male"), ("BE", 443, "male"), ("MU", 359, "male"), ("QU", 640, "male"), ("IO", 946, "female"), ("SN", 433, "female"), ("TH", 998, "female"), ("TW", 215, "female")]

def sounds(S):
    d = D / "assets/sound" / SID; d.mkdir(parents=True, exist_ok=True); z = zipfile.ZipFile(RAW / "Fukushima2015.zip"); X = {}; new = []
    for m, n, _ in CALLS:
        x, fs = sf.read(io.BytesIO(z.read(f"dataupload/{m}/{m}{n}.wav")), dtype="float32"); assert fs == 24414 and x.ndim == 1; X[m] = x / np.abs(x).max() * 0.89
    gap = np.zeros(int(.35 * fs), np.float32); parts = [gap[:len(gap) // 2]]
    for m, *_ in CALLS: parts += [X[m], gap]
    names = ", ".join(m.title() for m, *_ in CALLS)
    todo = [("eight-voices", "Eight different voices", np.concatenate(parts), "Fukushima2015.zip: " + ", ".join(f"{m}{n}.wav" for m, n, _ in CALLS),
             f"One separately recorded call from each of eight monkeys (in order: {names}), joined by this site with 0.35 s of silence between them. The monkeys were not answering each other.")]
    for m, n, sex in CALLS:
        todo.append((f"coo-{m.lower()}", f"Coo, monkey {m.title()} ({sex})", X[m], f"Fukushima2015.zip: {m}{n}.wav", "One call as segmented by the authors."))
    for i, title, x, src, note in todo:
        sf.write(d / f"{i}.wav", x, fs, subtype="PCM_16"); y = np.pad(x, int(.05 * fs)) if len(x) < fs else x
        if len(y) != len(x): sf.write(d / f"{i}.wav", y, fs, subtype="PCM_16"); note += " 0.05 s of silence added before and after."
        new.append(dict(id=f"macaque-{i}", species=SID, title=title, kind="Coo calls", files={"original": f"assets/sound/{SID}/{i}.wav"}, spectrogram=spec_png(y + 1e-7, fs, d / f"{i}.png", 4000, 1024 if len(y) > fs else 512, 60),
            source=dict(sample_rate=fs, duration_s=round(len(y) / fs, 3), file=src, sha256=S["Fukushima2015.zip"], doi="10.5061/dryad.7f4p9", url="https://zenodo.org/records/4945428", licence="CC0 1.0", citation=CITE),
            playback=note + " Each call scaled to a common peak level; no filtering."))
    # the remaining named monkeys, then the call types of the PrimaVoice set as labelled in its table
    pv = zipfile.ZipFile(RAW / "primavoice.zip"); rows = [r for r in csv.DictReader(io.StringIO(pv.read("Human_Macaque_Marmoset_NonVocal_Localizer/Localizer.csv").decode("utf-8-sig")), delimiter="\t") if r["main"] == "2_macaque"]; assert len(rows) == 24
    kinds = {"05_coo": ("Coo", "Coo calls"), "06_grunt": ("Grunt", "Grunts"), "07_aggressive": ("Aggressive call", "Aggressive calls"), "08_scream": ("Scream", "Screams")}; count = {}; extra = []
    for r in sorted(rows, key=lambda r: r["name"]):
        one, many = kinds[r["subcategory"]]; count[one] = n = count.get(one, 0) + 1; i = f"{r['subcategory'][3:]}-{n}"; f = f"Human_Macaque_Marmoset_NonVocal_Localizer/Localizer/{r['name']}.wav"
        x, fs = sf.read(io.BytesIO(pv.read(f)), dtype="float32"); assert fs == 48828 and x.ndim == 1; x = x / np.abs(x).max() * .89; sf.write(d / f"{i}.wav", x, fs, subtype="PCM_16")
        extra.append(dict(id=f"macaque-{i}", species=SID, title=f"{one} {n} ({r['sex']})", kind=many, files={"original": f"assets/sound/{SID}/{i}.wav"}, spectrogram=spec_png(x + 1e-7, fs, d / f"{i}.png", 12000, 1024, 60),
            source=dict(sample_rate=fs, duration_s=round(len(x) / fs, 3), file=f"{r['name']}.wav", sha256=S["primavoice.zip"], doi="10.5281/zenodo.15297317", url="https://zenodo.org/records/15297317", licence="CC BY 4.0", citation="Bodin C, Trapeau R, Belin P (2025) PrimaVoice: A Cross-Species Stimulus Set to Study Voice Processing in Primates. Zenodo. doi:10.5281/zenodo.15297317"),
            playback="Call recorded by M. Hauser (1991) and prepared by the authors of the set: duration set to 0.5 s, resampled, loudness equalised, 10 ms fade at each end. Call type and sex as labelled in the set. Scaled here to a common peak level."))
    new = new[:1] + [e for k in ("Grunts", "Aggressive calls", "Screams", "Coo calls") for e in extra if e["kind"] == k] + new[1:]
    lead = ["macaque-eight-voices"] + [f"macaque-{k}-{n}" for k in ("grunt", "aggressive", "scream") for n in (1, 4)] + ["macaque-coo-1"]  # species pages show the first eight
    new = [next(e for e in new if e["id"] == i) for i in lead] + [e for e in new if e["id"] not in lead]
    p = D / "data/sounds.json"; old = [s for s in json.load(open(p)) if s["species"] != SID]; json.dump(old + new, open(p, "w"), indent=1, ensure_ascii=False); print("sounds", len(old) + len(new), [n["source"]["duration_s"] for n in new])

def media(S):
    im = Image.open(RAW / "442814899.jpg").convert("RGB"); im.thumbnail((1200, 1200)); im.save(D / f"assets/photos/{SID}.jpg", quality=86)
    json.dump([dict(species=SID, asset=f"assets/photos/{SID}.jpg", title="Rhesus macaque, Bichpuri Range, Uttarakhand, India", page="https://www.inaturalist.org/observations/247886114", artist="Nicolás Tamargo", licence="CC0 1.0", source_sha256=S["442814899.jpg"], transformation="Resized; no other edits")],
              open(D / "data/photography-macaque.json", "w"), indent=1, ensure_ascii=False)
    p = D / "data/registry.json"; old = [r for r in json.load(open(p)) if r["species"] != SID]
    json.dump(old + [dict(species=SID, name="NIMH Macaque Template v2.0 (symmetric) with CHARM and SARM, TemplateFlow NMT31Sym", url="https://github.com/templateflow/tpl-NMT31Sym", licence="CC0 1.0", use="Brain atlas sections and surfaces"),
        dict(species=SID, name="Fukushima et al. (2015) coo call recordings", url="https://zenodo.org/records/4945428", licence="CC0 1.0", use="Recordings"),
        dict(species=SID, name="PrimaVoice cross-species stimulus set (macaque calls)", url="https://zenodo.org/records/15297317", licence="CC BY 4.0", use="Recordings")], open(p, "w"), indent=1, ensure_ascii=False)

MESHES = {"C": "AI R RT CL ML AL RTL CM RM RTM CPB RPB 45a 45b 44 M1 V1".split(), "S": "MG ICo PAG DVC".split()}

def atlas(S):
    def table(n): return {int(r[0]): (r[1], r[2]) for r in (l.split("\t") for l in (RAW / n).read_text().splitlines()[1:])}
    ims = {k: nib.load(RAW / k) for k in (IMG, CH, SA, MASK)}; aff = ims[IMG].affine; assert all(np.allclose(i.affine, aff) and nib.aff2axcodes(i.affine) == ("R", "A", "S") for i in ims.values()); sp = .25
    c, s = (np.asarray(ims[k].dataobj).astype(np.int32) for k in (CH, SA)); both = int(((c > 0) & (s > 0)).sum())
    seg = np.where(s > 0, s + 1000, c); mask = np.asarray(ims[MASK].dataobj) > 0; t = np.asarray(ims[IMG].dataobj, np.float32)
    names = {**table(CHT), **{k + 1000: v for k, v in table(SAT).items()}}
    ids, n = np.unique(seg, return_counts=True); full = dict(zip(ids.tolist(), n.tolist())); full.pop(0); assert set(full) <= set(names)
    w = np.nonzero(mask | (seg > 0)); st = 2; lo = [max(0, int(a.min()) - 4) // st * st for a in w]; hi = [min(z, l + -(-(int(a.max()) + 5 - l) // st) * st) for l, z, a in zip(lo, seg.shape, w)]; box = tuple(slice(a, b) for a, b in zip(lo, hi))
    q, u = seg[box], t[box]; sh = [k // st for k in q.shape]; q = q[:sh[0] * st, :sh[1] * st, :sh[2] * st]; u = u[:q.shape[0], :q.shape[1], :q.shape[2]]
    img = u.reshape(sh[0], st, sh[1], st, sh[2], st).mean((1, 3, 5)); lab0 = q[::st, ::st, ::st]; a, b = np.percentile(img[img > 0], [.5, 99.8]); img = (np.clip((img - a) / (b - a), 0, 1) * 255).round().astype(np.uint8)
    lut = np.zeros(max(full) + 1, np.uint16); regions = []
    for k, i in enumerate(sorted(full), 1):
        ac, nm = names[i]; nm = nm.replace("_", " "); col = "#%02x%02x%02x" % tuple(int(v * 255) for v in colorsys.hsv_to_rgb((k * .61803) % 1, .42 + .13 * (k % 3), .9 - .08 * (k % 2))); lut[i] = k
        regions.append(dict(index=k, source_id=i % 1000 if i > 1000 else i, atlas="SARM" if i > 1000 else "CHARM", acronym=ac, name=nm[0].upper() + nm[1:], color=col, voxels_source_grid=full[i], volume_mm3=round(full[i] * sp ** 3, 4), _k=i))
    lab = lut[lab0]; gone = [r["acronym"] for r in regions if not (lab == r["index"]).any()]
    out = D / "data/atlas" / SID; out.mkdir(parents=True, exist_ok=True); sizes = {"image-t1.u8.gz": write_gz(out / "image-t1.u8.gz", img), "labels.u16.gz": write_gz(out / "labels.u16.gz", lab)}
    def mesh(m, target, off, smooth=0):
        f0 = np.pad(m, 2).astype(np.float32); f0 = ndimage.gaussian_filter(f0, smooth) if smooth else f0
        v, f, _, _ = measure.marching_cubes(f0, .5); v, f = simplify((v - 2 + np.array(off) - np.array(lo) + .5) * sp, f, target); return dict(vertices=np.round(v, 3).ravel().tolist(), faces=f.ravel().tolist())
    meshes = [dict(id=0, acronym="brain", name="Whole brain", color="#b9bec4", **mesh(mask, 45000, (0, 0, 0), 1))]; boxes = ndimage.find_objects(seg); find = {(r["atlas"][0], r["acronym"].replace("area_", "")): r for r in regions}
    for g, acs in MESHES.items():
        for ac in acs:
            r = find[g, ac]; bx = boxes[r["_k"] - 1]; meshes.append(dict(id=r["_k"], acronym=r["acronym"].replace("area_", ""), name=r["name"], color=r["color"], **mesh(seg[bx] == r["_k"], 4000, [x.start for x in bx])))
    json.dump(meshes, open(out / "meshes.json", "w"), separators=(",", ":"))
    at = lambda ac, ax: float(np.argwhere(lab == find[ac]["index"])[:, ax].mean())   # anatomy must agree with the RAS header
    assert at(("C", "V1"), 1) < at(("C", "M1"), 1) < at(("C", "45a"), 1) and at(("S", "DVC"), 2) < at(("C", "AI"), 2) < at(("C", "M1"), 2)
    ai = int(round(at(("C", "AI"), 1)))
    for r in regions: del r["_k"]
    nc = sum(r["atlas"] == "CHARM" for r in regions)
    meta = dict(species=SID, title="NIMH Macaque Template v2.0 with the CHARM and SARM atlases", dims=list(img.shape), spacing_mm=[.5] * 3,
        view=dict(up="+z", names=dict(x="Sagittal", y="Coronal", z="Horizontal"), ends=dict(x=["L", "R"], y=["P", "A"], z=["V", "D"])), flip_display={"y": True, "z": True},
        images=[dict(file="image-t1.u8.gz", name="Average T1-weighted MRI of 31 macaques (NMT v2.0, symmetric)", window_source_units=[float(a), float(b)], kind="measured average")],
        labels=dict(file="labels.u16.gz", dtype="uint16", count=len(regions)), regions=regions, meshes="meshes.json", mesh_units="mm", mesh_note="Marching-cubes surfaces of the atlas labels on the 0.25 mm source grid, decimated for display.",
        provenance=dict(dataset="https://github.com/templateflow/tpl-NMT31Sym", licence="CC0 1.0", citation="Jung B, Taylor PA, Seidlitz J, et al. (2021). A comprehensive macaque fMRI pipeline and hierarchical atlas. NeuroImage 235:117997. doi:10.1016/j.neuroimage.2021.117997",
            additional_citation="Hartig R, Glen D, Jung B, et al. (2021). The Subcortical Atlas of the Rhesus Macaque (SARM) for neuroimaging. NeuroImage 235:117996. doi:10.1016/j.neuroimage.2021.117996", sha256={k: S[k] for k in (IMG, CH, SA, MASK, CHT, SAT)}),
        processing=["Source grid 400 × 400 × 300 at 0.25 mm, cropped to the brain. Template block-averaged and labels subsampled by nearest neighbour to 0.5 mm for the browser. Region volumes are counted on the source grid and cover both hemispheres.",
                    f"{nc} cortical regions from CHARM level 6 and {len(regions) - nc} subcortical regions from SARM level 6, the finest level of each atlas." + (f" In {both:,} source voxels both atlases carry a label; the SARM label is shown there." if both else "") + (f" Too small to appear at 0.5 mm: {', '.join(gone)}." if gone else ""),
                    "Axis directions are those of the file header (right, anterior, superior) and agree with the labelled anatomy.", "Region names are those of the atlas tables, with underscores replaced by spaces. Region colours were assigned for this site and carry no meaning.", "The template is symmetric: each scan entered the average twice, once mirrored, so it cannot show differences between left and right."], sizes_bytes=sizes)
    json.dump(meta, open(out / "meta.json", "w"), indent=1, ensure_ascii=False)
    g = img[:, ai, ::-1].T.astype(float); l = lab[:, ai, ::-1].T; pal = np.array([[0, 0, 0]] + [[int(r["color"][i:i + 2], 16) for i in (1, 3, 5)] for r in regions]); rgb = np.stack([g] * 3, -1); m = l > 0; rgb[m] = rgb[m] * .6 + pal[l[m]] * .4
    im = Image.fromarray(rgb.clip(0, 255).astype(np.uint8)); sc = min(340 / im.width, 240 / im.height); im = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS); cv = Image.new("RGB", (360, 260), (12, 14, 16)); cv.paste(im, ((360 - im.width) // 2, (260 - im.height) // 2)); cv.save(D / f"assets/atlas-thumbs/{SID}.jpg", quality=85)
    print("atlas", img.shape, nc, len(regions) - nc, "overlap", both, "lost", gone, sizes, (out / "meshes.json").stat().st_size)

if __name__ == "__main__":
    S = fetch(); sounds(S); media(S); atlas(S)
