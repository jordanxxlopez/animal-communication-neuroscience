"""Chimpanzee (version 3.5): brain atlas, recordings and photograph.

Sources:
  Juna.Chimp T1 template and Davi130 parcellation, https://zenodo.org/records/4738619, CC BY 4.0
  Gombe recordings 1971-73, demonstration tapes, https://zenodo.org/records/4986320 (Dryad doi:10.5061/dryad.5tq80), CC0
  Log of the adult recordings, https://zenodo.org/records/4979944, CC0
  Photograph: iNaturalist observation 127958395, CC BY 4.0
Run: python -I scripts/build_chimpanzee.py
"""
import colorsys, json, re, sys, urllib.request
from pathlib import Path
import numpy as np, nibabel as nib, soundfile as sf
from PIL import Image
from scipy import ndimage, signal
from skimage import measure
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_danionella import ROOT, D, sha, write_gz, simplify, spec_png

SID = "chimpanzee"; RAW = ROOT / "data/raw" / SID; Z = "https://zenodo.org/api/records/"
T1, LAB, CSV = "Juna_Chimp_T1_1mm_skull_stripped.nii.gz", "Davi130_1mm.nii.gz", "Davi130.csv"
FILES = {**{n: (f"{Z}4738619/files/{n}/content", "CC BY 4.0") for n in (T1, LAB, CSV)},
         "DemoThesis2.wav": (Z + "4986320/files/Demo%20Thesis%202.wav/content", "CC0 1.0"), "DemoThesis3.wav": (Z + "4986320/files/Demo%20Thesis%203.wav/content", "CC0 1.0"),
         "infants_v2.xlsx": (Z + "4986320/files/All%20Infants_3July2014final_v2.xlsx/content", "CC0 1.0"), "AdultDirSounds.xls": (Z + "4979944/files/AdultDirSounds11Dec14Final.xls/content", "CC0 1.0"),
         "217300479.jpg": ("https://inaturalist-open-data.s3.amazonaws.com/photos/217300479/original.jpg", "CC BY 4.0")}
ADULT = ("10.1038/sdata.2015.27", "Plooij FX, van de Rijt-Plooij H, Fischer M, Wilson ML, Pusey A (2015) An archive of longitudinal recordings of the vocalizations of adult Gombe chimpanzees. Scientific Data 2:150027. doi:10.1038/sdata.2015.27")
YOUNG = ("10.1038/sdata.2014.25", "Plooij FX, van de Rijt-Plooij H, Fischer M, Pusey A (2014) Longitudinal recordings of the vocalizations of immature Gombe chimpanzees for developmental studies. Scientific Data 1:140025. doi:10.1038/sdata.2014.25")

def fetch():
    RAW.mkdir(parents=True, exist_ok=True); man = []
    for n, (u, lic) in FILES.items():
        if not (RAW / n).exists():
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "acn-site-builder/1.0"})) as r, open(RAW / n, "wb") as f:
                while b := r.read(1 << 20): f.write(b)
        man.append(dict(path=f"data/raw/{SID}/{n}", url=u, bytes=(RAW / n).stat().st_size, sha256=sha(RAW / n), licence=lic))
    json.dump(man, open(ROOT / "research/sources-2026-12-chimpanzee.json", "w"), indent=1, ensure_ascii=False)
    return {m["path"].split("/")[-1]: m["sha256"] for m in man}

# The demonstration tapes hold clips in the order of their Macaulay Library catalogue numbers. The recordist speaks the record number before
# each clip; those numbers were transcribed and agree with the archive's log. Clips whose number could not be tied to the log are left out.
# id, title, kind, tape, start (s), end (s), catalogue number, log entry
CLIPS = json.loads((Path(__file__).resolve().parent / "chimpanzee_clips.json").read_text())

def sounds(S):
    d = D / "assets/sound" / SID; d.mkdir(parents=True, exist_ok=True); new = []
    for i, title, kind, tape, a, b, ml, log in CLIPS:
        n = f"DemoThesis{tape}.wav"; x, fs = sf.read(RAW / n, start=int(a * 96000), frames=int((b - a) * 96000), dtype="float32"); assert fs == 96000 and x.ndim == 1
        x = signal.resample_poly(x, 1, 2); fs = 48000; x = signal.sosfiltfilt(signal.butter(4, 50, "high", fs=fs, output="sos"), x); k = int(.02 * fs); r = np.linspace(0, 1, k); x[:k] *= r; x[-k:] *= r[::-1]; x = (x / np.abs(x).max() * .89).astype(np.float32)
        sf.write(d / f"{i}.wav", x, fs, subtype="PCM_16"); doi, cite = ADULT if ml in ADULTS else YOUNG
        new.append(dict(id=f"chimp-{i}", species=SID, title=title, kind=kind, files={"original": f"assets/sound/{SID}/{i}.wav"}, spectrogram=spec_png(x + 1e-7, fs, d / f"{i}.png", 6000, 2048 if b - a > 4 else 1024, 60),
            source=dict(sample_rate=fs, duration_s=round(len(x) / fs, 3), file=f"Demo Thesis {tape}.wav, {a:g}–{b:g} s", sha256=S[n], doi=doi, url="https://zenodo.org/records/4986320", licence="CC0 1.0", citation=cite),
            playback=f"Wild chimpanzees at Gombe, Tanzania, 1971–73. The archive’s log for this clip (Macaulay Library {ml}) reads: “{log}”. Cut from the archive’s demonstration tape, resampled from 96 to 48 kHz, filtered to remove rumble below 50 Hz and scaled to a common peak level."))
    p = D / "data/sounds.json"; old = [s for s in json.load(open(p)) if s["species"] != SID]; json.dump(old + new, open(p, "w"), indent=1, ensure_ascii=False); print("sounds", len(old) + len(new), len(new))
def adult_numbers():
    import xlrd
    s = xlrd.open_workbook(RAW / "AdultDirSounds.xls").sheet_by_index(0); return {int(float(v)) for v in s.col_values(0)[1:] if str(v).strip()}

def media(S):
    im = Image.open(RAW / "217300479.jpg").convert("RGB"); im.thumbnail((1200, 1200)); im.save(D / f"assets/photos/{SID}.jpg", quality=86)
    json.dump([dict(species=SID, asset=f"assets/photos/{SID}.jpg", title="Eastern chimpanzee, Uganda", page="https://www.inaturalist.org/observations/127958395", artist="Wairambar Rainforest", licence="CC BY 4.0", source_sha256=S["217300479.jpg"], transformation="Resized; no other edits")],
              open(D / "data/photography-chimpanzee.json", "w"), indent=1, ensure_ascii=False)
    p = D / "data/registry.json"; old = [r for r in json.load(open(p)) if r["species"] != SID]
    json.dump(old + [dict(species=SID, name="Juna.Chimp T1 template and Davi130 parcellation", url="https://zenodo.org/records/4738619", licence="CC BY 4.0", use="Brain atlas sections and surfaces"),
        dict(species=SID, name="Gombe chimpanzee recordings, 1971–73 (Plooij et al.)", url="https://zenodo.org/records/4986320", licence="CC0 1.0", use="Recordings"),
        dict(species=SID, name="Log of the adult Gombe recordings (Plooij et al.)", url="https://zenodo.org/records/4979944", licence="CC0 1.0", use="Identification of recordings")], open(p, "w"), indent=1, ensure_ascii=False)

FIX = {"Infertior": "inferior", "Gryus": "gyrus", "Partietal": "parietal", "Nuclues": "nucleus", "Orbito-frontal": "orbitofrontal"}
def name(raw):
    s = raw.strip().replace("-", ", ").replace("Orbito, frontal", "Orbito-frontal").replace("_", " ")
    for a, b in FIX.items(): s = s.replace(a, b)
    w = [x if re.fullmatch(r"[IVX]+[AB]*,?|PML,?|[AB]", x) else x.lower() for x in s.split()]
    s = " ".join(w).replace("crus i ", "crus I ").replace("crus ii ", "crus II "); return s[0].upper() + s[1:]
MESHES = "aTTG pTTG aSTG pSTG mIFG pIFG aIns Th Amy HC mPrCG".split()

def atlas(S):
    im, lb = (nib.as_closest_canonical(nib.load(RAW / n)) for n in (T1, LAB)); assert np.allclose(im.affine, lb.affine) and im.shape == lb.shape
    t = np.asarray(im.dataobj, np.float32); seg = np.asarray(lb.dataobj).round().astype(np.uint16); mask = ndimage.binary_fill_holes(t > 0); assert not ((seg > 0) & ~mask).any()
    rows = [l.split(",") for l in (RAW / CSV).read_text(encoding="utf-8-sig").splitlines()[1:] if l.strip()]; assert [int(r[0]) for r in rows] == list(range(1, 131))
    w = np.nonzero(mask); lo = [max(0, int(a.min()) - 3) for a in w]; hi = [min(z, int(a.max()) + 4) for a, z in zip(w, seg.shape)]; box = tuple(slice(a, b) for a, b in zip(lo, hi)); t, seg, mask = t[box], seg[box], mask[box]
    a, b = np.percentile(t[mask], [.5, 99.8]); img = (np.clip((t - a) / (b - a), 0, 1) * mask * 255).round().astype(np.uint8); regions = []
    for i, nm, lobe, ac, *_ in rows:
        k = int(i); side, ac = ac.strip().split(".", 1); g = (k + 1) // 2; col = "#%02x%02x%02x" % tuple(int(v * 255) for v in colorsys.hsv_to_rgb((g * .61803) % 1, .42 + .13 * (g % 3), .9 - .08 * (g % 2)))
        n = int((seg == k).sum()); assert n; regions.append(dict(index=k, source_id=k, atlas="Davi130", acronym=f"{side}.{ac}", name=f"{name(nm)}, {'left' if side == 'L' else 'right'}", color=col, voxels_source_grid=n, volume_mm3=float(n)))
    out = D / "data/atlas" / SID; out.mkdir(parents=True, exist_ok=True); sizes = {"image-t1.u8.gz": write_gz(out / "image-t1.u8.gz", img), "labels.u16.gz": write_gz(out / "labels.u16.gz", seg)}
    def mesh(m, target, smooth):
        f0 = ndimage.gaussian_filter(np.pad(m, 2).astype(np.float32), smooth); v, f, _, _ = measure.marching_cubes(f0, .5); v, f = simplify(v - 1.5, f, target); return dict(vertices=np.round(v, 2).ravel().tolist(), faces=f.ravel().tolist())
    meshes = [dict(id=0, acronym="brain", name="Whole brain", color="#b9bec4", **mesh(mask, 45000, .8))]
    for ac in MESHES:
        for s in "LR": r = next(r for r in regions if r["acronym"] == f"{s}.{ac}"); meshes.append(dict(id=r["index"], acronym=r["acronym"], name=r["name"], color=r["color"], **mesh(seg == r["index"], 3000, .6)))
    json.dump(meshes, open(out / "meshes.json", "w"), separators=(",", ":"))
    c = {r["acronym"]: np.argwhere(seg == r["index"]).mean(0) for r in regions}   # anatomy must agree with the RAS axes
    assert all(c["L." + k][0] < c["R." + k][0] for k in ("aTTG", "pIFG", "Th", "HC")) and c["L.Calc"][1] < c["L.aTTG"][1] < c["L.aSFG"][1] and c["L.CerVIII"][2] < c["L.aTTG"][2] < c["L.sPrCG"][2]
    meta = dict(species=SID, title="Juna.Chimp template with the Davi130 parcellation", dims=list(img.shape), spacing_mm=[1.0] * 3,
        view=dict(up="+z", names=dict(x="Sagittal", y="Coronal", z="Horizontal"), ends=dict(x=["L", "R"], y=["P", "A"], z=["V", "D"])), flip_display={"y": True, "z": True},
        images=[dict(file="image-t1.u8.gz", name="Average T1-weighted chimpanzee MRI (Juna.Chimp template)", window_source_units=[float(a), float(b)], kind="measured average")],
        labels=dict(file="labels.u16.gz", dtype="uint16", count=len(regions)), regions=regions, meshes="meshes.json", mesh_units="mm", mesh_note="Marching-cubes surfaces of the atlas labels on the 1 mm source grid, lightly smoothed and decimated for display.",
        provenance=dict(dataset="https://zenodo.org/records/4738619", licence="CC BY 4.0", citation="Vickery S, Hopkins WD, Sherwood CC, et al. (2020). Chimpanzee brain morphometry utilizing standardized MRI preprocessing and macroanatomical annotations. eLife 9:e60136. doi:10.7554/eLife.60136", sha256={k: S[k] for k in (T1, LAB, CSV)}),
        processing=["Source grid 1 mm, cropped to the brain; image and labels otherwise unresampled.", "65 regions in each hemisphere (130 in total), drawn by the authors from visible folds and landmarks of the template.",
                    "Left and right follow the file header and agree with the L and R labels of the atlas.", "Region names are those of the atlas table, with spelling corrected and the hemisphere added. Region colours were assigned for this site and carry no meaning."], sizes_bytes=sizes)
    json.dump(meta, open(out / "meta.json", "w"), indent=1, ensure_ascii=False)
    y = int(round(c["L.pTTG"][1])); g = img[:, y, ::-1].T.astype(float); l = seg[:, y, ::-1].T; pal = np.array([[0, 0, 0]] + [[int(r["color"][i:i + 2], 16) for i in (1, 3, 5)] for r in regions]); rgb = np.stack([g] * 3, -1); m = l > 0; rgb[m] = rgb[m] * .6 + pal[l[m]] * .4
    im = Image.fromarray(rgb.clip(0, 255).astype(np.uint8)); sc = min(340 / im.width, 240 / im.height); im = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS); cv = Image.new("RGB", (360, 260), (12, 14, 16)); cv.paste(im, ((360 - im.width) // 2, (260 - im.height) // 2)); cv.save(D / f"assets/atlas-thumbs/{SID}.jpg", quality=85)
    print("atlas", img.shape, len(regions), sizes, (out / "meshes.json").stat().st_size); print([r["name"] for r in regions][::2])

if __name__ == "__main__":
    S = fetch(); ADULTS = adult_numbers(); sounds(S); media(S); atlas(S)
