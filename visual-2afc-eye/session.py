"""One atomic snapshot: a header followed by the active votes, one JSON per line."""
import json
import math
import os
import secrets
from pathlib import Path

from design import CREDIT, next_trial, wins_matrix
from scale import fit


class Stale(ValueError):
    """Another request changed this view."""


class Session:
    def __init__(self, catalog, directory, trials=None):
        self.catalog = catalog
        self.n = len(catalog.names)
        self.folder = Path(directory)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / 'votes.jsonl'
        self.guard = (self.folder / '.writer.lock').open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.guard.seek(0)
                msvcrt.locking(self.guard.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.start(trials)
        except BaseException:
            self.close()
            raise

    def close(self):
        self.guard.close()

    def start(self, trials):
        if trials is not None and trials < 1:
            raise ValueError('--trials must be positive')
        if self.path.exists():
            with self.path.open(encoding='utf8') as f:
                self.meta = json.loads(next(f, ''))
                rows = [json.loads(line) for line in f]
            if (self.meta.get('format') != 1 or
                    self.meta.get('catalog') != self.catalog.fingerprint or
                    trials not in (None, self.meta['total'])):
                raise ValueError('catalog or trial budget changed; use a new session directory')
            if len(rows) > self.meta['total']:
                raise ValueError('too many votes')
            for row in rows:
                scene, a, b = row['trial']
                if not (0 <= scene < len(self.catalog.scenes) and 0 <= a < self.n and
                        0 <= b < self.n and a != b and row['choice'] in CREDIT):
                    raise ValueError('invalid stored vote')
            self.rows = rows
        else:
            pairs = math.comb(self.n, 2)
            scenes = len(self.catalog.scenes)
            # Two matched folders are an explicit list of pairs: show each scene.
            # Larger sets get at most two rounds by default, even with many scenes.
            default_trials = scenes if pairs == 1 else pairs * min(2, scenes)
            self.meta = dict(format=1, catalog=self.catalog.fingerprint, names=self.catalog.names,
                             scenes=self.catalog.scene_names, seed=secrets.randbits(63),
                             total=trials or default_trials)
            self.rows = []
            self.save(self.rows)
        self.advance()

    def save(self, rows):
        # Same-directory replacement keeps the old snapshot intact on a failed write.
        pending = self.path.with_suffix('.pending')
        with pending.open('w', encoding='utf8') as f:
            for record in [self.meta, *rows]:
                f.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(pending, self.path)

    def advance(self):
        self.ticket = secrets.token_urlsafe(18)
        self.current = (next_trial(self.n, len(self.catalog.scenes), self.meta['seed'], self.rows)
                        if len(self.rows) < self.meta['total'] else None)

    def public(self):
        state = dict(done=len(self.rows), total=self.meta['total'], ticket=self.ticket)
        if self.current is not None:
            state['images'] = self.catalog.urls(self.current)
        else:
            scores, _ = fit(wins_matrix(self.n, self.rows))
            state['ranking'] = sorted(zip(self.catalog.names, scores.tolist()),
                                      key=lambda item: -item[1])
        return state

    def change(self, ticket, action):
        if ticket != self.ticket:
            raise Stale('refresh the current pair')
        if action == 'undo' and self.rows:
            rows = self.rows[:-1]
        elif action in CREDIT and self.current is not None:
            rows = [*self.rows, dict(trial=self.current, choice=action)]
        else:
            raise ValueError('action unavailable')
        self.save(rows)
        self.rows = rows
        self.advance()
        return self.public()
