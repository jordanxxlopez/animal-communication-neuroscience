"""Danionella cerebrum (version 3.2): brain atlas, recordings, photograph and research video.
Downloads the originals into data/raw/danionella/ when they are missing (about 730 MB, mostly the atlas template).

Sources:
  Atlas dc_mixed_hhg6 v1.0  https://gin.g-node.org/danionella/dc_atlas  CC BY-NC-SA 4.0  (Kadobianskyi et al. 2026, doi:10.1038/s41592-026-03351-z)
  Audio S1-S2, Movies S1, S2, S5 and Fig. 1A of Cook et al. 2024, doi:10.1073/pnas.2314017121, CC BY 4.0 (PMC open-access copy)
Run: python -I scripts/build_danionella.py
"""
import hashlib, json, re, subprocess, urllib.request
from pathlib import Path
import numpy as np, nibabel as nib, soundfile as sf, matplotlib, gzip, fast_simplification
from PIL import Image
from scipy import signal, ndimage
from skimage import measure

ROOT = Path(__file__).resolve().parents[1]; RAW = ROOT / "data/raw/danionella"; D = ROOT / "website/dist"; SID = "danionella"
A = "https://gin.g-node.org/danionella/dc_atlas/raw/master/atlases/dc_mixed_hhg6/1.0/"; P = "https://pmc-oa-opendata.s3.amazonaws.com/PMC10927587.1/"
FILES = {"reference.nii.gz": A + "template/reference.nii.gz", "segmentation.nii.gz": A + "segmentation/MECE/1.0/segmentation.nii.gz",
         "dc_label_descriptions.txt": A + "segmentation/MECE/1.0/dc_label_descriptions.txt",
         **{f"pnas.2314017121{s}": P + f"pnas.2314017121{s}" for s in (".sm01.mp4", ".sm02.mp4", ".sm05.mp4", ".sm10.wav", ".sm11.wav", "fig01.jpg")}}
CITE = "Cook VANO, Groneberg AH, Hoffmann M, Kadobianskyi M, Veith J, Schulze L, Henninger J, Britz R, Judkewitz B (2024) Ultrafast sound production mechanism in one of the smallest vertebrates. PNAS 121:e2314017121. doi:10.1073/pnas.2314017121"
DOI = "https://doi.org/10.1073/pnas.2314017121"

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()

def fetch():
    RAW.mkdir(parents=True, exist_ok=True); man = []
    for n, u in FILES.items():
        if not (RAW / n).exists():
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "acn-site-builder/1.0"})) as r, open(RAW / n, "wb") as f:
                while c := r.read(1 << 20): f.write(c)
        man.append(dict(path=f"data/raw/danionella/{n}", url=u, bytes=(RAW / n).stat().st_size, sha256=sha(RAW / n), licence="CC BY-NC-SA 4.0" if u.startswith(A) else "CC BY 4.0"))
    json.dump(man, open(ROOT / "research/sources-2026-12-danionella.json", "w"), indent=1, ensure_ascii=False)
    return {m["path"].split("/")[-1]: m["sha256"] for m in man}

def write_gz(path, arr):
    with gzip.GzipFile(path, "wb", compresslevel=9, mtime=0) as f: f.write(np.asfortranarray(arr).tobytes(order="F"))
    return path.stat().st_size

def simplify(v, f, target):
    if len(f) > target: v, f = fast_simplification.simplify(v.astype(np.float32), f.astype(np.int32), target_reduction=1 - target / len(f))
    return np.asarray(v), np.asarray(f)

MESHES = "TS DON AON MaON PON T SO NLL VIII MON CON MPN PGl CP TeO CCe-m Dl Dm Dp Dc Vv PPa PAGr MAC GL Hv".split()

# The NIfTI header carries a generic affine whose "superior" axis contradicts the labelled anatomy (the hypothalamus would lie
# above the cerebellum). BrainGlobe's packaging script for this atlas (atlas_scripts/danionella_cerebrum_mixed.py) gives the
# orientation as "las": the array starts at left, anterior, superior. atlas() checks this against the labels.
ORIENT = dict(x=["L", "R"], y=["A", "P"], z=["D", "V"])

def atlas(S):
    ti, li = nib.load(RAW / "reference.nii.gz"), nib.load(RAW / "segmentation.nii.gz")
    assert ti.shape == li.shape and nib.aff2axcodes(ti.affine) == nib.aff2axcodes(li.affine) == ("L", "P", "S")   # generic header; see ORIENT
    sp = float(li.header.get_zooms()[0]); seg = np.rint(np.asarray(li.dataobj, np.float32)).astype(np.int16); T = np.asarray(ti.dataobj, np.float32)
    names = {int(m[1]): (m[5], m[6], "#%02x%02x%02x" % tuple(int(m[i]) for i in (2, 3, 4)))
             for m in re.finditer(r'^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+\S+\s+\d\s+\d\s+"(\S+) \((.*)\)"', (RAW / "dc_label_descriptions.txt").read_text(), re.M)}
    ids, n = np.unique(seg, return_counts=True); full = dict(zip(ids.tolist(), n.tolist())); full.pop(0); assert set(full) <= set(names), set(full) - set(names)
    w = np.nonzero(seg); lo = [max(0, int(a.min()) - 12) for a in w]; st = 3
    hi = [l + ((min(s, int(a.max()) + 13) - l) // st) * st for l, s, a in zip(lo, seg.shape, w)]; box = tuple(slice(a, b) for a, b in zip(lo, hi))
    s, t = seg[box], T[box]; sh = [k // st for k in s.shape]
    img = t.reshape(sh[0], st, sh[1], st, sh[2], st).mean((1, 3, 5)); lab0 = s[1::st, 1::st, 1::st]
    a, b = np.percentile(img[lab0 > 0], [0.5, 99.7]); img = (np.clip((img - a) / (b - a), 0, 1) * 255).round().astype(np.uint8)
    lut = np.zeros(max(full) + 1, np.uint16); regions = []
    for k, i in enumerate(sorted(full), 1):
        ac, nm, col = names[i]; lut[i] = k
        regions.append(dict(index=k, source_id=i, acronym=ac, name=nm[0].upper() + nm[1:], color=col, voxels_source_grid=full[i], volume_mm3=round(full[i] * sp ** 3, 6)))
    lab = lut[lab0]; gone = [r["acronym"] for r in regions if not (lab == r["index"]).any()]
    out = D / "data/atlas" / SID; out.mkdir(parents=True, exist_ok=True)
    sizes = {"image-reference.u8.gz": write_gz(out / "image-reference.u8.gz", img), "labels.u16.gz": write_gz(out / "labels.u16.gz", lab)}
    at = lambda a, ax: float(np.argwhere(lab == next(r["index"] for r in regions if r["acronym"] == a))[:, ax].mean())
    assert at("CCe-m", 2) < at("Hv", 2) and at("Had", 2) < at("Hc", 2) < at("Pit", 2) and at("GL", 1) < at("TeO", 1) < at("X", 1)
    def mesh(mask, step, target, off):
        v, f, _, _ = measure.marching_cubes(np.pad(mask, 1).astype(np.uint8), 0.5, step_size=step); v, f = simplify((v - 1 + np.array(off) - 1) * sp, f, target)
        return dict(vertices=np.round(v, 4).ravel().tolist(), faces=f.ravel().tolist())
    meshes = [dict(id=0, acronym="brain", name="Whole brain", color="#b9bec4", **mesh(s > 0, 4, 30000, (0, 0, 0)))]; by = {r["acronym"]: r for r in regions}
    boxes = ndimage.find_objects(np.where(s > 0, s, 0))
    for ac in MESHES:
        r = by[ac]; bx = boxes[r["source_id"] - 1]
        meshes.append(dict(id=r["source_id"], acronym=ac, name=r["name"], color=r["color"], **mesh(s[bx] == r["source_id"], 1 if r["voxels_source_grid"] < 4e5 else 2, 5000, [q.start for q in bx])))
    json.dump(meshes, open(out / "meshes.json", "w"), separators=(",", ":"))
    meta = dict(species=SID, title="Danionella cerebrum reference brain atlas (dc_mixed_hhg6, v1.0)", dims=list(img.shape), spacing_mm=[round(sp * st, 4)] * 3,
        view=dict(up="-z", names=dict(x="Sagittal", y="Coronal", z="Horizontal"), ends=ORIENT), flip_display={"y": False, "z": False},
        images=[dict(file="image-reference.u8.gz", name="Average reference template of 21 adult fish", window_source_units=[float(a), float(b)], kind="measured average")],
        labels=dict(file="labels.u16.gz", dtype="uint16", count=len(regions)), regions=regions, meshes="meshes.json", mesh_units="mm",
        mesh_note="Marching-cubes surfaces of the atlas labels on the 2.5 µm source grid, decimated for display.",
        provenance=dict(dataset="https://gin.g-node.org/danionella/dc_atlas (atlases/dc_mixed_hhg6/1.0)", licence="CC BY-NC-SA 4.0 (non-commercial use; adaptations under the same licence)",
            citation="Kadobianskyi M, Henninger J, Markov D, Groneberg A, Veith J, Renz M, Atabay KD, Reddien PW, Maler L, Judkewitz B (2026). Multimodal reference brain atlas of adult Danionella cerebrum. Nature Methods. doi:10.1038/s41592-026-03351-z",
            sha256={k: S[k] for k in ("reference.nii.gz", "segmentation.nii.gz", "dc_label_descriptions.txt")}),
        processing=[f"Source grid {' × '.join(map(str, seg.shape))} at 2.5 µm, cropped to the labelled brain with a 30 µm margin.",
                    "Template block-averaged and labels subsampled by nearest neighbour to 7.5 µm for the browser. Region volumes are counted on the source grid.",
                    "Axis directions follow the BrainGlobe packaging of this atlas (orientation “las”: first voxel at left, anterior, superior). They agree with the labelled anatomy; the generic direction codes in the file header do not and were not used.",
                    "The label file holds " + str(len(regions)) + " labels; five of them (names beginning “Remaining”) cover tissue not assigned to a named structure." + (f" Too small to appear in the 7.5 µm sections: {', '.join(gone)}." if gone else ""),
                    "Display window: 0.5th–99.7th percentile of labelled voxels. Region names, spellings and colours are those of the atlas files. This adapted copy is shared under CC BY-NC-SA 4.0."],
        sizes_bytes=sizes)
    json.dump(meta, open(out / "meta.json", "w"), indent=1, ensure_ascii=False)
    # preview: horizontal section, anterior to the left
    k = int(np.argmax([(np.unique(lab[:, :, z]).size) for z in range(lab.shape[2])])); g = img[:, :, k].astype(float); l = lab[:, :, k]; rgb = np.stack([g] * 3, -1)
    pal = np.zeros((len(regions) + 1, 3))
    for r in regions: pal[r["index"]] = [int(r["color"][i:i + 2], 16) for i in (1, 3, 5)]
    m = l > 0; rgb[m] = rgb[m] * .6 + pal[l[m]] * .4; im = Image.fromarray(rgb.clip(0, 255).astype(np.uint8))
    W, H = 360, 260; sc = min((W - 20) / im.width, (H - 20) / im.height); im = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
    cv = Image.new("RGB", (W, H), (12, 14, 16)); cv.paste(im, ((W - im.width) // 2, (H - im.height) // 2)); cv.save(D / f"assets/atlas-thumbs/{SID}.jpg", quality=85)
    print("atlas", img.shape, len(regions), "labels; lost at display grid:", gone, sizes, "meshes", (out / "meshes.json").stat().st_size)

def spec_png(x, fs, out, fmax, nperseg, db=70):
    hop = nperseg // 4; f, t, Z = signal.spectrogram(x, fs, window="hann", nperseg=nperseg, noverlap=nperseg - hop); keep = f <= fmax
    L = 10 * np.log10(Z[keep] + 1e-20); top = np.percentile(L, 99.8); Z = np.clip((L - (top - db)) / db, 0, 1)[::-1]
    Image.fromarray((matplotlib.colormaps["magma"](Z)[..., :3] * 255).astype(np.uint8)).resize((900, 260), Image.BILINEAR).save(out, optimize=True)
    return dict(file=str(out.relative_to(D)), t1=round(len(x) / fs, 4), f0=0.0, f1=round(float(f[keep][-1]), 1), db_range=db, nperseg=nperseg, hop=hop, window="hann")

def sounds(S):
    d = D / "assets/sound" / SID; d.mkdir(parents=True, exist_ok=True); new = []
    for i, src, title, secs, note in (("fig1", ".sm11.wav", "Long burst of pulses", 60, "Audio S2 of the paper, the clip shown in its Fig. 1."),
                                      ("sequence", ".sm10.wav", "Typical sequence", 30, "First 30 s of Audio S1 of the paper.")):
        n = f"pnas.2314017121{src}"; x, fs = sf.read(RAW / n, dtype="float32"); x = x[:int(secs * fs)]
        sf.write(d / f"{i}.wav", x / np.abs(x).max() * 0.89, fs, subtype="PCM_16")
        new.append(dict(id=f"danionella-{i}", species=SID, title=title, kind="Pulse bursts", files={"original": f"assets/sound/{SID}/{i}.wav"}, spectrogram=spec_png(x, fs, d / f"{i}.png", 25000, 512 if i == "fig1" else 1024),
            source=dict(sample_rate=fs, duration_s=round(len(x) / fs, 3), file=n, sha256=S[n], doi="10.1073/pnas.2314017121", url=DOI, licence="CC BY 4.0", citation=CITE),
            playback=note + " Hydrophone recording, scaled to a common peak level; no filtering. Playback loudness does not represent the loudness in water."))
    p = D / "data/sounds.json"; old = [s for s in json.load(open(p)) if s["species"] != SID]; json.dump(old + new, open(p, "w"), indent=1, ensure_ascii=False); print("sounds", len(old) + len(new))

def media(S):
    im = Image.open(RAW / "pnas.2314017121fig01.jpg").convert("RGB"); k = im.width / 1600
    im = im.crop([int(v * k) for v in (42, 74, 655, 296)]); im.thumbnail((1200, 1200)); im.save(D / f"assets/photos/{SID}.jpg", quality=88)
    # tile version for portrait crops: the front of the fish, above the sex symbol printed in the panel
    t = Image.open(RAW / "pnas.2314017121fig01.jpg").convert("RGB").crop([int(v * k) for v in (46, 78, 288, 240)]); t.save(D / f"assets/photos/{SID}-tile.jpg", quality=88)
    out = D / "assets/video" / SID; out.mkdir(parents=True, exist_ok=True); vids = []
    for n, title, text in (("01", "Males vocalize in social contexts", "Danionella swimming in their home tank, with the spectrogram of the audio below."),
                           ("02", "One-sided compression of the swim bladder produces a pulse", "A male filmed from below at 8,000 frames per second, played 100 times slower."),
                           ("05", "Calls of 120 pulses per second alternate between left and right", "Filmed at 5,000 frames per second, played 100 times slower. The strip below shows the pixels along the white line across the swim bladder.")):
        src = RAW / f"pnas.2314017121.sm{n}.mp4"; dst = out / f"movie-s{int(n)}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)], check=True)
        vids.append(dict(species=SID, id=f"Movie S{int(n)}", title=title, description=text, credit="Cook et al. (2024)", doi="10.1073/pnas.2314017121", url=DOI, licence="CC BY 4.0", source_file=src.name, source_sha256=S[src.name],
            web_file=str(dst.relative_to(D)), transformation="Re-encoded to H.264/AAC MP4 for browser playback (ffmpeg, CRF 23); frames, timing and audio content otherwise unchanged."))
    json.dump(vids, open(D / "data/videos-danionella.json", "w"), indent=1, ensure_ascii=False)
    json.dump([dict(species=SID, asset=f"assets/photos/{SID}.jpg", title="Fig. 1A", page=DOI, artist="Cook et al. (2024)", licence="CC BY 4.0", source_sha256=S["pnas.2314017121fig01.jpg"], transformation="Panel A cropped from the published figure and resized; no other edits. A tighter crop of the same panel (danionella-tile.jpg) is used on small tiles")],
              open(D / "data/photography-danionella.json", "w"), indent=1, ensure_ascii=False)
    p = D / "data/registry.json"; old = [r for r in json.load(open(p)) if r["species"] != SID]
    json.dump(old + [dict(species=SID, name="Danionella cerebrum brain atlas repository, dc_mixed_hhg6 v1.0", url="https://gin.g-node.org/danionella/dc_atlas", licence="CC BY-NC-SA 4.0", use="Brain atlas sections and surfaces"),
        dict(species=SID, name="Cook et al. (2024) supplementary audio, video and Fig. 1A", url=DOI, licence="CC BY 4.0", use="Two recordings, three videos, photograph")], open(p, "w"), indent=1, ensure_ascii=False)
    print("video", [v.stat().st_size for v in out.iterdir()])

if __name__ == "__main__":
    S = fetch(); sounds(S); media(S); atlas(S)
