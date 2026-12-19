"""Compare fixed patches and a narrow corridor in the left viewport."""
from pathlib import Path
import sys
from PIL import Image
import numpy as np

root = Path(__file__).resolve().parents[3]/'Saved/Reports/Tests/Alpes'
# Three rows upstream of the bikes. Coordinates selected using the Forest
# captures. These are spot measurements, not route detection or a speed test.
centres = {'Trees':(400,420,420), 'MeadowRide':(370,370,370), 'ScreeRide':(370,370,370)}


def luminance(file):
    with Image.open(file) as im:
        if im.size!=(1600,900):
            raise ValueError('Expected 800 x 900 per view')
        return np.asarray(im.convert('L'),dtype='f')


def contrast(file, xs):
    a = luminance(file)
    differences = []
    for y,x in zip((450,490,525),xs):
        def level(dx):
            return a[y-6:y+6,x+dx-8:x+dx+8].mean()
        differences.append(level(0)-.5*(level(-60)+level(60)))
    return np.mean(differences)


def corridor(file, xs):
    # The log crosses a different row as the bike advances. Keep the original
    # fixed result and also summarize a continuous band. A bright stone can
    # still win the local search, so this is only a proxy for visual contrast.
    a = luminance(file)
    samples = []
    for y in range(450,526,5):
        x = round(np.interp(y,(450,490,525),xs))
        row = a[y-3:y+3,:800].mean(axis=0)
        avg = np.convolve(row,np.ones(16)/16.,mode='same')
        centre = x-24+np.argmax(avg[x-24:x+25])
        samples.append(avg[centre]-.5*(avg[centre-60]+avg[centre+60]))
    return np.median(samples)


if __name__=='__main__':
    captures = {'Trees': 'Forest', 'MeadowRide': 'Meadow', 'ScreeRide': 'Scree'}
    batches = sys.argv[1:]
    if not batches:
        raise SystemExit('Pass one or more Test-VistaViews batch names')
    print('Left viewport, grayscale differences above shoulders. Camera positions may differ.')
    for measure, description in [(contrast,'Mean of 3 fixed patches'),
                                 (corridor,'Median of 16 rows, brightest 16px patch within +/-24px')]:
        print(description)
        for quality in ('Default','Low'):
            for frame,xs in centres.items():
                values = [measure(root/batch/quality/captures[frame]/'Saved'/(frame+'.png'), xs) for batch in batches]
                print(quality, frame, *(f'{name} = {value:.1f}' for name,value in zip(batches,values)))
