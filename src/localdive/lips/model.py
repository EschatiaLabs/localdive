"""FLARE Large in PyTorch, for reading lips and for learning one face.

FLARE is by Jing-Xuan Zhang (https://github.com/jxzhanggg/FLARE, MIT). Its picture layers are based
on ConvNeXt (Meta, MIT). This version is shortened from SkySilent (Heath Sun, MIT). The names of the
layers are those of the published weights.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import torch
import torch.nn.functional as F
from torch import Tensor, nn

DIM, HEADS, KEY_HEADS, LAYERS = 768, 12, 2, 18
DECODER_LAYERS, DECODER_HEADS, HIDDEN = 6, 4, 3072
VOCABULARY = 1000
PAD, EOS, UNKNOWN = 1, 2, 3

KeyValue = tuple[Tensor, Tensor]


class RMSNorm(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.weight = nn.Parameter(torch.ones(DIM))

    def forward(self, x: Tensor) -> Tensor:
        return self.weight * x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + 1e-6)


class ChannelNorm(nn.LayerNorm):
    """Layer norm over the channels of (N, C, ...)."""

    def __init__(self, channels: int) -> None:
        super().__init__(channels, eps=1e-6)

    def forward(self, x: Tensor) -> Tensor:
        return super().forward(x.movedim(1, -1)).movedim(-1, 1)


class Block(nn.Module):
    def __init__(self, channels: int, kernel: int) -> None:
        super().__init__()
        self.dwconv = nn.Conv2d(channels, channels, kernel, padding=kernel // 2, groups=channels)
        self.norm = nn.LayerNorm(channels, eps=1e-6)
        self.pwconv1 = nn.Linear(channels, 4 * channels)
        self.pwconv2 = nn.Linear(4 * channels, channels)
        self.gamma = nn.Parameter(torch.ones(channels))

    def forward(self, x: Tensor) -> Tensor:
        y = self.norm(self.dwconv(x).permute(0, 2, 3, 1))
        y = self.gamma * self.pwconv2(F.gelu(self.pwconv1(y)))
        out: Tensor = x + y.permute(0, 3, 1, 2)
        return out


class Trunk(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        sizes = (96, 192, 384, DIM)
        self.downsample_layers = nn.ModuleList([nn.Identity()])
        for i in range(3):
            shrink = nn.Conv2d(sizes[i], sizes[i + 1], 2, stride=2, padding=1 if i == 1 else 0)
            self.downsample_layers.append(nn.Sequential(ChannelNorm(sizes[i]), shrink))
        self.stages = nn.ModuleList(
            nn.Sequential(Block(size, kernel), Block(size, kernel))
            for size, kernel in zip(sizes, (7, 7, 5, 3), strict=True)
        )
        self.norm = nn.LayerNorm(DIM, eps=1e-6)

    def forward(self, x: Tensor) -> Tensor:
        for shrink, stage in zip(self.downsample_layers, self.stages, strict=True):
            x = stage(shrink(x))
        out: Tensor = self.norm(x.mean((-2, -1)))
        return out


class Pictures(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        first = nn.Conv3d(1, 96, (5, 4, 4), stride=(1, 4, 4), padding=(2, 0, 0), bias=False)
        self.frontend3D = nn.Sequential(first, ChannelNorm(96))
        self.trunk = Trunk()

    def forward(self, x: Tensor) -> Tensor:
        batch, _, frames = x.shape[:3]
        x = self.frontend3D(x).transpose(1, 2).flatten(0, 1)
        out: Tensor = self.trunk(x).view(batch, frames, DIM)
        return out


class FrontEnd(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.resnet = Pictures()
        self.proj = nn.Linear(DIM, DIM)

    def forward(self, x: Tensor) -> Tensor:
        out: Tensor = self.proj(self.resnet(x))
        return out


def _rotation(frames: int, device: torch.device) -> KeyValue:
    part = DIM // HEADS
    rates = 1.0 / (1_000_000.0 ** (torch.arange(0, part, 2, device=device).float() / part))
    half = torch.outer(torch.arange(frames, device=device).float(), rates)
    angles = torch.cat((half, half), -1)
    return angles.cos(), angles.sin()


def _rotate(x: Tensor, cos: Tensor, sin: Tensor) -> Tensor:
    first, second = x.chunk(2, -1)
    return x * cos + torch.cat((-second, first), -1) * sin


class SelfAttention(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        part = DIM // HEADS
        self.q_proj = nn.Linear(DIM, DIM)
        self.k_proj = nn.Linear(DIM, KEY_HEADS * part)
        self.v_proj = nn.Linear(DIM, KEY_HEADS * part)
        self.o_proj = nn.Linear(DIM, DIM, bias=False)

    def forward(self, x: Tensor, cos: Tensor, sin: Tensor) -> Tensor:
        batch, frames, _ = x.shape
        q = self.q_proj(x).view(batch, frames, HEADS, -1).transpose(1, 2)
        k = self.k_proj(x).view(batch, frames, KEY_HEADS, -1).transpose(1, 2)
        v = self.v_proj(x).view(batch, frames, KEY_HEADS, -1).transpose(1, 2)
        q, k = _rotate(q, cos, sin), _rotate(k, cos, sin)
        times = HEADS // KEY_HEADS
        k, v = k.repeat_interleave(times, 1), v.repeat_interleave(times, 1)
        out = F.scaled_dot_product_attention(q, k, v)
        result: Tensor = self.o_proj(out.transpose(1, 2).reshape(batch, frames, DIM))
        return result


class FeedForward(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.gate_proj = nn.Linear(DIM, HIDDEN, bias=False)
        self.up_proj = nn.Linear(DIM, HIDDEN, bias=False)
        self.down_proj = nn.Linear(HIDDEN, DIM, bias=False)

    def forward(self, x: Tensor) -> Tensor:
        out: Tensor = self.down_proj(F.silu(self.gate_proj(x)) * self.up_proj(x))
        return out


class _Swap(nn.Module):
    def forward(self, x: Tensor) -> Tensor:
        return x.transpose(1, 2)


class _TimeConv(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.conv = nn.Conv1d(DIM, DIM, 15, padding=7, groups=DIM)

    def forward(self, x: Tensor) -> Tensor:
        out: Tensor = self.conv(x)
        return out


class Convolution(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.net = nn.Sequential(
            RMSNorm(),
            nn.Linear(DIM, 2 * DIM),
            _Swap(),
            nn.GLU(1),
            _TimeConv(),
            _Swap(),
            RMSNorm(),
            nn.SiLU(),
            nn.Linear(DIM, DIM),
        )

    def forward(self, x: Tensor) -> Tensor:
        out: Tensor = self.net(x)
        return out


class EncoderLayer(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.self_attn = SelfAttention()
        self.mlp1, self.mlp2 = FeedForward(), FeedForward()
        self.conv = Convolution()
        self.input_layernorm1, self.input_layernorm2 = RMSNorm(), RMSNorm()
        self.input_layernorm3, self.post_layernorm = RMSNorm(), RMSNorm()

    def forward(self, x: Tensor, cos: Tensor, sin: Tensor) -> Tensor:
        x = x + 0.5 * self.mlp1(self.input_layernorm1(x))
        x = x + self.self_attn(self.input_layernorm2(x), cos, sin)
        x = x + self.conv(x)
        x = x + 0.5 * self.mlp2(self.input_layernorm3(x))
        out: Tensor = self.post_layernorm(x)
        return out


class Encoder(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.lip = FrontEnd()
        self.layer_norm = nn.LayerNorm(3 * DIM)
        self.post_extract_proj = nn.Linear(3 * DIM, DIM)
        self.layers = nn.ModuleList(EncoderLayer() for _ in range(LAYERS))

    def look(self, mouth: Tensor) -> Tensor:
        """(1, 1, T, 88, 88) to (1, T, DIM). FLARE also takes sound and the whole face: zeros."""
        seen = self.lip(mouth)
        empty = torch.zeros_like(seen)
        out: Tensor = self.post_extract_proj(self.layer_norm(torch.cat((empty, empty, seen), -1)))
        return out

    def think(self, x: Tensor) -> Tensor:
        cos, sin = _rotation(x.shape[1], x.device)
        for layer in self.layers:
            x = layer(x, cos, sin)
        return x


class Attention(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.q_proj, self.k_proj = nn.Linear(DIM, DIM), nn.Linear(DIM, DIM)
        self.v_proj, self.out_proj = nn.Linear(DIM, DIM), nn.Linear(DIM, DIM)

    @staticmethod
    def _heads(x: Tensor) -> Tensor:
        return x.view(x.shape[0], x.shape[1], DECODER_HEADS, -1).transpose(1, 2)

    def sides(self, x: Tensor) -> KeyValue:
        return self._heads(self.k_proj(x)), self._heads(self.v_proj(x))

    def forward(self, x: Tensor, sides: KeyValue, causal: bool = False) -> Tensor:
        out = F.scaled_dot_product_attention(self._heads(self.q_proj(x)), *sides, is_causal=causal)
        result: Tensor = self.out_proj(out.transpose(1, 2).reshape(x.shape))
        return result


class DecoderLayer(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.self_attn, self.encoder_attn = Attention(), Attention()
        self.self_attn_layer_norm = nn.LayerNorm(DIM)
        self.encoder_attn_layer_norm = nn.LayerNorm(DIM)
        self.final_layer_norm = nn.LayerNorm(DIM)
        self.fc1, self.fc2 = nn.Linear(DIM, HIDDEN), nn.Linear(HIDDEN, DIM)

    def forward(self, x: Tensor, seen: KeyValue, past: KeyValue | None) -> tuple[Tensor, KeyValue]:
        h = self.self_attn_layer_norm(x)
        own = self.self_attn.sides(h)
        if past is not None:
            own = torch.cat((past[0], own[0]), 2), torch.cat((past[1], own[1]), 2)
        x = x + self.self_attn(h, own, causal=past is None and x.shape[1] > 1)
        x = x + self.encoder_attn(self.encoder_attn_layer_norm(x), seen)
        x = x + self.fc2(F.relu(self.fc1(self.final_layer_norm(x))))
        return x, own


def positions() -> Tensor:
    half = DIM // 2
    rates = torch.exp(torch.arange(half).float() * -(math.log(10000) / (half - 1)))
    angles = torch.arange(1024).float()[:, None] * rates[None]
    return torch.cat((angles.sin(), angles.cos()), 1)


class Decoder(nn.Module):
    positions: Tensor

    def __init__(self) -> None:
        super().__init__()
        self.embed_tokens = nn.Embedding(VOCABULARY, DIM)
        self.layers = nn.ModuleList(DecoderLayer() for _ in range(DECODER_LAYERS))
        self.layer_norm = nn.LayerNorm(DIM)
        self.register_buffer("positions", positions(), persistent=False)

    def memory(self, encoded: Tensor) -> list[KeyValue]:
        return [layer.encoder_attn.sides(encoded) for layer in self.layers]  # type: ignore[union-attr, operator]

    def forward(
        self, tokens: Tensor, memory: list[KeyValue], past: list[KeyValue] | None = None
    ) -> tuple[Tensor, list[KeyValue]]:
        """Scores of the token after each of ``tokens``. ``past`` is what earlier calls returned."""
        start = PAD + 1 + (past[0][0].shape[2] if past else 0)
        x = self.embed_tokens(tokens) + self.positions[start : start + tokens.shape[1]]
        kept: list[KeyValue] = []
        for i, layer in enumerate(self.layers):
            x, own = layer(x, memory[i], past[i] if past else None)
            kept.append(own)
        return self.layer_norm(x) @ self.embed_tokens.weight.t(), kept


class Flare(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.encoder = Encoder()
        self.decoder = Decoder()


@dataclass(frozen=True)
class Found:
    tokens: list[int]
    score: float


@torch.inference_mode()
def search(decoder: Decoder, encoded: Tensor, beam: int = 10) -> list[Found]:
    """The most likely sentences for one clip, best first, with the beam search of fairseq."""
    longest = encoded.shape[1]
    memory = [
        (k.expand(beam, -1, -1, -1), v.expand(beam, -1, -1, -1)) for k, v in decoder.memory(encoded)
    ]
    tokens = torch.full((beam, 1), EOS)
    scores = torch.full((beam,), -math.inf)
    scores[0] = 0.0  # All rows start the same, so only one of them counts.
    past: list[KeyValue] | None = None
    finished: list[Found] = []
    for step in range(longest + 1):
        logits, past = decoder(tokens[:, -1:], memory, past)
        logs = logits[:, -1].log_softmax(-1)
        logs[:, PAD] = -math.inf
        if step == 0:
            logs[:, EOS] = -math.inf
        elif step == longest:
            logs[:, :EOS] = logs[:, EOS + 1 :] = -math.inf
        top, places = (scores[:, None] + logs).view(-1).topk(2 * beam)
        rows: list[int] = []
        words: list[int] = []
        kept: list[float] = []
        for rank, (score, place) in enumerate(zip(top.tolist(), places.tolist(), strict=True)):
            if score == -math.inf:
                break
            row, word = divmod(place, VOCABULARY)
            if word == EOS:
                if rank < beam:
                    finished.append(Found(tokens[row, 1:].tolist(), score / (step + 1)))
            elif len(rows) < beam:
                rows.append(row)
                words.append(word)
                kept.append(score)
        if len(finished) >= beam or not rows:
            break
        spare = beam - len(rows)
        order = torch.tensor(rows + rows[-1:] * spare)
        tokens = torch.cat((tokens[order], torch.tensor(words + words[-1:] * spare)[:, None]), 1)
        scores = torch.tensor(kept + [-math.inf] * spare)
        past = [(k[order], v[order]) for k, v in past]
    return sorted(finished, key=lambda found: -found.score)[:beam]
