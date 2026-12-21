"""Optional local reversible mapping vault; never place beside shareable outputs."""
import json, os, re, base64, secrets
from pathlib import Path
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
MAGIC=b'CA-VAULT-1\0'
def _key(password,salt):
    if not isinstance(password,str) or not password: raise ValueError('Vault requires a nonempty password')
    return Scrypt(salt=salt,length=32,n=2**15,r=8,p=1).derive(password.encode())
def save_vault(path, mapping, password):
    path=Path(path); salt=secrets.token_bytes(16); nonce=secrets.token_bytes(12)
    data=json.dumps(mapping.values,ensure_ascii=False).encode()
    blob=MAGIC+salt+nonce+AESGCM(_key(password,salt)).encrypt(nonce,data,MAGIC)
    with path.open('xb') as f: f.write(blob)
def load_vault(path,password):
    try:
        b=Path(path).read_bytes(); n=len(MAGIC)
        if not b.startswith(MAGIC): raise ValueError()
        values=json.loads(AESGCM(_key(password,b[n:n+16])).decrypt(b[n+16:n+28],b[n+28:],MAGIC))
        if not isinstance(values,dict) or any(not isinstance(k,str) or not isinstance(v,str) or not k or not v for k,v in values.items()) or len(set(values.values()))!=len(values): raise ValueError()
        return values
    except Exception: raise ValueError('Vault could not be authenticated or read') from None
def restore_text(text,values):
    reverse={v:k for k,v in values.items()}
    if len(reverse)!=len(values): raise ValueError('Ambiguous mapping')
    if not reverse:return text
    return re.sub('|'.join(re.escape(v) for v in sorted(reverse,key=len,reverse=True)),lambda m:reverse[m.group()],text)


def unmatched_aliases(text, values):
    # Generated tokens use twelve uppercase letters; include all known field prefixes.
    pattern=r'\b(?:(?:[A-Z][A-Z0-9]*_)+[A-Z]{12}|PA_[A-Z]{5})\b'
    return set(re.findall(pattern,text,re.I))-set(values.values())
