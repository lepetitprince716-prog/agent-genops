from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn


class _Residual(nn.Module):
    def __init__(self, width: int) -> None:
        super().__init__()
        self.conv_block = nn.Sequential(
            nn.ReflectionPad2d(1), nn.Conv2d(width, width, 3), nn.InstanceNorm2d(width), nn.ReLU(True),
            nn.ReflectionPad2d(1), nn.Conv2d(width, width, 3), nn.InstanceNorm2d(width),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.conv_block(x)


class ContourNet(nn.Module):
    """Generator layout of informative-drawings (MIT), 3 residual blocks."""

    def __init__(self) -> None:
        super().__init__()
        self.model0 = nn.Sequential(nn.ReflectionPad2d(3), nn.Conv2d(3, 64, 7), nn.InstanceNorm2d(64), nn.ReLU(True))
        down: list[nn.Module] = []
        up: list[nn.Module] = []
        for a, b in ((64, 128), (128, 256)):
            down += [nn.Conv2d(a, b, 3, stride=2, padding=1), nn.InstanceNorm2d(b), nn.ReLU(True)]
        for a, b in ((256, 128), (128, 64)):
            up += [nn.ConvTranspose2d(a, b, 3, stride=2, padding=1, output_padding=1), nn.InstanceNorm2d(b), nn.ReLU(True)]
        self.model1 = nn.Sequential(*down)
        self.model2 = nn.Sequential(*[_Residual(256) for _ in range(3)])
        self.model3 = nn.Sequential(*up)
        self.model4 = nn.Sequential(nn.ReflectionPad2d(3), nn.Conv2d(64, 1, 7), nn.Sigmoid())

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.model4(self.model3(self.model2(self.model1(self.model0(x)))))


class _Skip(nn.Module):
    def __init__(self, outer: int, inner: int, inside: nn.Module | None, first: int | None = None) -> None:
        super().__init__()
        self.first = first is not None
        down = nn.Conv2d(first or outer, inner, 4, stride=2, padding=1)
        up = nn.ConvTranspose2d(inner if inside is None else inner * 2, outer, 4, stride=2, padding=1)
        if self.first:
            layers = [down, inside, nn.ReLU(True), up, nn.Tanh()]
        elif inside is None:
            layers = [nn.LeakyReLU(0.2, True), down, nn.ReLU(True), up, nn.InstanceNorm2d(outer)]
        else:
            layers = [nn.LeakyReLU(0.2, True), down, nn.InstanceNorm2d(inner), inside,
                      nn.ReLU(True), up, nn.InstanceNorm2d(outer)]
        self.model = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # The in-place LeakyReLU rewrites x before it is concatenated; the released weights were trained that way.
        y = self.model(x)
        return y if self.first else torch.cat([x, y], 1)


class SketchNet(nn.Module):
    """U-Net layout of Anime2Sketch (MIT)."""

    def __init__(self) -> None:
        super().__init__()
        block: nn.Module = _Skip(512, 512, None)
        for outer, inner in ((512, 512), (512, 512), (512, 512), (256, 512), (128, 256), (64, 128)):
            block = _Skip(outer, inner, block)
        self.model = _Skip(1, 64, block, first=3)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.model(x)


def _load(net: nn.Module, path: Path) -> nn.Module:
    state = torch.load(path, map_location="cpu", weights_only=True)
    net.load_state_dict({k.removeprefix("module."): v for k, v in state.items()})
    return net.eval()


def _run(net: nn.Module, rgb: np.ndarray, multiple: int) -> np.ndarray:
    h, w = rgb.shape[:2]
    padded = np.pad(rgb, ((0, -h % multiple), (0, -w % multiple), (0, 0)), mode="edge")
    x = torch.from_numpy(padded.transpose(2, 0, 1).copy()).float()[None]
    with torch.inference_mode():
        return net(x)[0, 0, :h, :w].numpy()


def contour_darkness(rgb: np.ndarray, weights: Path) -> np.ndarray:
    return 1 - _run(_load(ContourNet(), weights), rgb, 4)


def sketch_darkness(rgb: np.ndarray, weights: Path) -> np.ndarray:
    return (1 - _run(_load(SketchNet(), weights), rgb * 2 - 1, 256)) / 2
