from __future__ import annotations

from dataclasses import dataclass
from math import hypot


@dataclass
class Track:
    track_id: str
    centroid: tuple[float, float]
    last_seen_frame: int
    visitor_id: str
    is_staff: bool = False


class CentroidTracker:
    """Small dependency-free tracker used as a fallback when ByteTrack is unavailable."""

    def __init__(self, max_distance: float = 90.0, ttl_frames: int = 45) -> None:
        self.max_distance = max_distance
        self.ttl_frames = ttl_frames
        self._next_id = 1
        self.tracks: dict[str, Track] = {}

    def update(self, detections: list[tuple[float, float]], frame_index: int) -> list[Track]:
        active = {
            track_id: track
            for track_id, track in self.tracks.items()
            if frame_index - track.last_seen_frame <= self.ttl_frames
        }
        self.tracks = active
        assigned: list[Track] = []
        for centroid in detections:
            candidate = None
            candidate_distance = self.max_distance
            for track in self.tracks.values():
                distance = hypot(centroid[0] - track.centroid[0], centroid[1] - track.centroid[1])
                if distance < candidate_distance:
                    candidate = track
                    candidate_distance = distance
            if candidate:
                candidate.centroid = centroid
                candidate.last_seen_frame = frame_index
                assigned.append(candidate)
            else:
                track_id = f"T{self._next_id:05d}"
                visitor_id = f"VIS_{self._next_id:05d}"
                self._next_id += 1
                track = Track(track_id=track_id, centroid=centroid, last_seen_frame=frame_index, visitor_id=visitor_id)
                self.tracks[track_id] = track
                assigned.append(track)
        return assigned
