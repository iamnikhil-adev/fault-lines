"""G5: train a tiny model for 100 steps on CUDA and record that the loss falls."""

import json
from pathlib import Path

import torch

torch.manual_seed(0)
assert torch.cuda.is_available(), "no CUDA device"
dev = torch.device("cuda")

x = torch.randn(4096, 64, device=dev)
y = (x @ torch.randn(64, 1, device=dev)).tanh()
model = torch.nn.Sequential(torch.nn.Linear(64, 128), torch.nn.GELU(), torch.nn.Linear(128, 1)).to(
    dev
)
opt = torch.optim.AdamW(model.parameters(), lr=3e-3)
losses = []
for _ in range(100):
    loss = torch.nn.functional.mse_loss(model(x), y)
    opt.zero_grad()
    loss.backward()
    opt.step()
    losses.append(loss.item())

assert next(model.parameters()).is_cuda
assert losses[-1] < losses[0] / 2, losses
result = {
    "device": dev.type,
    "gpu": torch.cuda.get_device_name(0),
    "arch": torch.cuda.get_device_capability(0),
    "torch": torch.__version__,
    "steps": len(losses),
    "loss_first": losses[0],
    "loss_last": losses[-1],
}
out = Path(__file__).parents[1] / "docs" / "results" / "g5_torch.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
