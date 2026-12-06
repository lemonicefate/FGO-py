from pponnxcr import TextSystem
from fgoLogging import getLogger,logit
logger=getLogger('Ocr')

# Stage counters use narrow glyphs: PaddleOCR sometimes reads a '1' as I, i, l, r, or |.
_STAGE_DIGIT_TRANSLATION = str.maketrans({'I':'1', 'i':'1', 'r':'1', 'l':'1', '|':'1'})

def parseStageNumber(raw):
    text = raw.strip().translate(_STAGE_DIGIT_TRANSLATION)
    if not text or not text.isascii() or not text.isdecimal():
        raise ValueError(f'Invalid stage OCR result: {raw!r}')
    stage = int(text)
    if stage <= 0:
        raise ValueError(f'Stage must be positive: {raw!r}')
    return stage

class Ocr(TextSystem):
    @logit(logger)
    def __call__(self,img):return super().ocr_single_line(img)[0]
    def ocrInt(self,img):return int('0'+''.join(i for i in self(img)if i.isdigit()))
    def ocrText(self,img):return self(img)
    @logit(logger,transform=lambda x:'|'.join(x))
    def ocrArea(self,img):return[i.text for i in self.detect_and_ocr(img)]
