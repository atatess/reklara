# Which GPU did Colab hand out? Glimmer 30B in BF16 needs about 56 GB.
import json, subprocess, shutil, torch
p = torch.cuda.get_device_properties(0)
info = {"name": p.name, "vram_gib": round(p.total_memory / 2**30, 1), "torch": torch.__version__,
        "disk_free_gb": round(shutil.disk_usage("/content").free / 2**30, 1),
        "ram_gb": round(int(open("/proc/meminfo").readline().split()[1]) / 2**20, 1)}
print(json.dumps(info))
print(subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout)
(OUT / "000_gpu.json").write_text(json.dumps(info), encoding="utf-8")
NS["GPU_OK"] = info["vram_gib"] >= 60
