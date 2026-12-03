import subprocess
from types import SimpleNamespace

import numpy as np

from backend.worker import Transcriber


def test_transcriber_passes_pcm_not_path(tmp_path):
    import imageio_ffmpeg

    path=tmp_path/"source.wav"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-nostdin","-v","error","-f","lavfi","-i",
                    "sine=frequency=440:duration=2","-ar","44100","-ac","2",str(path)],check=True,timeout=15)
    transcriber=Transcriber()

    class Model:
        def transcribe(self, samples, **kwargs):
            assert isinstance(samples,np.ndarray)
            assert samples.dtype==np.float32
            assert samples.shape==(32000,)
            assert np.max(np.abs(samples))<=1
            assert kwargs["vad_filter"] is True
            assert kwargs["word_timestamps"] is True
            return iter([SimpleNamespace(start=.25,end=1.75,text=" synthetic ")]),None

    transcriber.model=Model()
    spans=transcriber(path,tmp_path)
    assert len(spans)==1
    assert spans[0].start_ms==250 and spans[0].end_ms==1750
    assert spans[0].text=="synthetic"
