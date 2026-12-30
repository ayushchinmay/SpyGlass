"""Source-noise masking shared with frontend/src/local/noise.ts. Never mutate input fixtures."""
import re

CITATION = re.compile(r"^[ \t]*(?:references|bibliography|works cited|sources|citations)[ \t]*:?[ \t]*$|^[ \t]*(?:(?:source|sources|citation|references?|retrieved from|available at|accessed)[ \t]*:[ \t]*|\[\d{1,3}\][ \t]+)(?=[^\r\n]*(?:https?://|www\.|doi:|10\.\d{4,9}/|\b(?:19|20)\d{2}\b))[^\r\n]*",re.I|re.M)
LINK = re.compile(r"""(?:https?://|www\.)[^\s<>"\[\]]+|[\w.%+-]+@[\w.-]+\.[a-z]{2,}""",re.I)


def clean(text):
    def preserve(m):
        return ' ' * len(m.group(0))
    return LINK.sub(preserve, CITATION.sub(preserve, text.replace('\r\n','\n'))).strip()
