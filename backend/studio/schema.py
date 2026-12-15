from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Point(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    start: float = Field(ge=0)


class Letter(Point):
    glyph: str = Field(pattern="^[A-Z']$")
    score: float = Field(ge=0, le=1)


class Word(Point):
    letters: list[Letter] = Field(default_factory=list)
    end: float
    text: str = Field(min_length=1, max_length=500)
    line: bool
    alignment: Literal["estimated", "whisper", "ctc", "edited"]
    confidence: float | None = None


class Chord(Point):
    end: float
    symbol: str = Field(min_length=1, max_length=30)
    root: str | None
    quality: str | None
    bass: str | None
    fit: float | None = None
    review: bool
    alternatives: list[str] = Field(default_factory=list, max_length=2)
    reasons: list[str] = Field(default_factory=list, max_length=8)


class Section(Point):
    name: str = Field(min_length=1, max_length=120)


class Score(BaseModel):
    version: Literal[1]
    words: list[Word]
    chords: list[Chord]
    sections: list[Section] = Field(min_length=1)

    @model_validator(mode="after")
    def chronological(self):
        if self.sections[0].start != 0:
            raise ValueError("The first section must begin at zero")
        for items in (self.words, self.chords, self.sections):
            if any(a.start > b.start for a, b in zip(items, items[1:])):
                raise ValueError("Events must be in playback order")
        if any(e.end < e.start for e in self.words + self.chords):
            raise ValueError("An end time precedes its start")
        return self


class TempoChange(Point):
    bpm: int = Field(gt=0)


class Analysis(Score):
    duration: float
    config: str
    language: str | None
    key: str | None
    keyEstimates: list[dict]
    tempo: float | None
    tempoMap: list[TempoChange] = Field(default_factory=list)
    meter: str | None
    beats: list[float]
    downbeats: list[float]
    warnings: list[str]
    waveform: list[float]
    tracks: dict[str, list[int]] = Field(default_factory=dict)
    seconds: float


class Update(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    score: Score | None = None
    restore: bool = False
