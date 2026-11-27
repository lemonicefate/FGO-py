import cv2,numpy
from pathlib import Path
from pponnxcr import TextSystem
from fgoLogging import getLogger,logit
logger=getLogger('Ocr')

# Stage counters use narrow glyphs: PaddleOCR sometimes reads a '1' as I, i, l, or |.
_STAGE_DIGIT_TRANSLATION = str.maketrans({'I':'1', 'i':'1', 'l':'1', '|':'1'})

def parseStageNumber(raw):
    text = raw.strip().translate(_STAGE_DIGIT_TRANSLATION)
    if not text or not text.isascii() or not text.isdecimal():
        raise ValueError(f'Invalid stage OCR result: {raw!r}')
    stage = int(text)
    if stage <= 0:
        raise ValueError(f'Stage must be positive: {raw!r}')
    return stage

def _stageMask(gray):
    return cv2.threshold(gray,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)[1]

def _matchStageTemplate(mask,folder):
    # Optional, locally supplied fixed-font templates for 1..3 only.
    if folder is None:return None
    folder=Path(folder)
    scores=[]
    for digit in (1,2,3):
        path=folder/f'{digit}.png'
        try:
            data=path.read_bytes()
            if not data:return None
            image=cv2.imdecode(numpy.frombuffer(data,numpy.uint8),cv2.IMREAD_GRAYSCALE)
        except (OSError,cv2.error):return None
        if image is None or image.shape!=mask.shape or image.max()==image.min():return None
        score=float(cv2.matchTemplate(mask,_stageMask(image),cv2.TM_CCORR_NORMED)[0,0])
        if not numpy.isfinite(score):return None
        scores.append((score,digit))
    scores.sort(reverse=True)
    best,second=scores[:2]
    if best[0]>=.90 and best[0]-second[0]>=.20:return best[1]
    return None

def readStageNumber(image,recognize,templateFolder=None):
    # Preserve valid raw reads; preprocessing is only a fallback for invalid text.
    if not isinstance(image,numpy.ndarray) or image.ndim!=3 or image.shape[2]!=3 or not image.size or image.dtype!=numpy.uint8:
        raise ValueError('Expected non-empty uint8 BGR stage crop')
    try:return parseStageNumber(recognize(image))
    except ValueError as rawError:
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        if int(gray.max())-int(gray.min())<32:raise
        mask=_stageMask(gray)
        candidates=[]
        for variant in (gray,mask):
            try:candidates.append(parseStageNumber(recognize(cv2.cvtColor(variant,cv2.COLOR_GRAY2BGR))))
            except ValueError:pass
        if len(candidates)==2 and candidates[0]==candidates[1]:
            logger.debug(f'Stage OCR preprocessing recovered {candidates[0]}')
            return candidates[0]
        # Never let a template override conflicting valid OCR or guess without OCR evidence.
        if len(candidates)==1 and _matchStageTemplate(mask,templateFolder)==candidates[0]:
            logger.debug(f'Stage OCR template corroborated {candidates[0]}')
            return candidates[0]
        raise rawError

class Ocr(TextSystem):
    @logit(logger)
    def __call__(self,img):return super().ocr_single_line(img)[0]
    def ocrInt(self,img):return int('0'+''.join(i for i in self(img)if i.isdigit()))
    def ocrText(self,img):return self(img)
    @logit(logger,transform=lambda x:'|'.join(x))
    def ocrArea(self,img):return[i.text for i in self.detect_and_ocr(img)]
