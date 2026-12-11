"""Read a flat image folder or aligned version folders into a blind PNG bank."""
import hashlib
import io
import json
import secrets
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp'}


def images(directory):
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)


def display_copy(path):
    """Preserve full geometry. Only normalized display pixels enter the PNG."""
    with Image.open(path) as src:
        if getattr(src, 'is_animated', False):
            raise ValueError(f'animated input is not supported: {path.name}')
        im = ImageOps.exif_transpose(src)
        alpha = (im.convert('RGBA').getchannel('A')
                 if 'A' in im.getbands() or 'transparency' in im.info else None)
        if profile := im.info.get('icc_profile'):
            source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            color = im if im.mode in ('RGB', 'CMYK', 'L', 'LAB') else im.convert('RGB')
            im = ImageCms.profileToProfile(color, source, ImageCms.createProfile('sRGB'),
                                           outputMode='RGB')
        elif im.mode not in ('RGB', 'L', 'I;16'):
            im = im.convert('RGB')
        if alpha is not None:
            im.putalpha(alpha)
        im.info.clear()
        output = io.BytesIO()
        im.save(output, 'PNG', compress_level=3)
        return output.getvalue()


class Catalog:
    def __init__(self, directory):
        root = Path(directory)
        files = images(root)
        groups = sorted(p for p in root.iterdir() if p.is_dir() and images(p))
        reference = root / '_reference'
        if files and groups:
            raise ValueError('choose flat files or version folders, not both')
        if files:
            self.names = [p.name for p in files]
            scenes = [('images', files, None)]
        else:
            versions = [p for p in groups if p != reference]
            self.names = [p.name for p in versions]
            keys = [p.name for p in images(versions[0])] if versions else []
            if any([p.name for p in images(d)] != keys for d in groups):
                raise ValueError('all version and reference folders need identical filenames')
            scenes = [(k, [d / k for d in versions], reference / k if reference in groups else None)
                      for k in keys]
        if len(self.names) < 2:
            raise ValueError('need at least two candidates')
        self.bank = {}
        self.scenes = []
        self.scene_names = []
        signature = []
        for name, candidates, ref in scenes:
            tokens, digests = [], []
            for path in candidates + ([ref] if ref else []):
                png = display_copy(path)
                token = secrets.token_hex(16)
                self.bank[token] = png
                tokens.append(token)
                digests.append(hashlib.sha256(png).hexdigest())
            self.scenes.append(tokens)
            self.scene_names.append(name)
            signature.append((name, digests))
        self.fingerprint = hashlib.sha256(json.dumps([self.names, signature]).encode()).hexdigest()

    def urls(self, trial):
        scene, left, right = trial
        tokens = self.scenes[scene]
        slots = [tokens[left], tokens[right]]
        if len(tokens) > len(self.names):
            slots.insert(1, tokens[-1])
        return ['/image/' + token for token in slots]
