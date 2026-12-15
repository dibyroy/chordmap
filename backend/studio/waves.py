"""Signed min/max envelopes from decoded PCM on one common time grid."""

import numpy as np

STEMS = ("drums", "bass", "other", "vocals")
BINS = 1024


class Envelopes:
    def __init__(self, mix):
        self.edges = np.linspace(0, len(mix), min(BINS, len(mix)) + 1, dtype=int)
        self.tracks = {"mix": self._read(mix, 0, len(self.edges) - 1)}
        self.written = 0

    def _read(self, samples, begin, end):
        left, right = self.edges[begin], self.edges[end]
        part = samples[left:right]
        indices = self.edges[begin:end] - left
        extrema = np.column_stack((
            np.minimum.reduceat(part, indices),
            np.maximum.reduceat(part, indices),
        ))
        return np.rint(extrema.ravel() * 4096).astype(int).tolist()

    def extend(self, channels, through):
        # Consume complete bins only. A later crossfade can still change
        # samples beyond the last finalized chunk.
        end = int(self.edges.searchsorted(through, side="right")) - 1
        if end <= self.written:
            return
        for name, signal in zip(STEMS, channels, strict=True):
            self.tracks[name] = self.tracks.get(name, []) + self._read(signal, self.written, end)
        self.written = end
