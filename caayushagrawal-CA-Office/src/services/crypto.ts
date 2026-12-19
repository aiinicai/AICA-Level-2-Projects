/**
 * Browser-side cryptography for CA Office
 * AES-GCM encryption for chat and vault, PBKDF2 hashing for passwords
 */

export async function hashPassword(password: string, salt: string = 'ca_office_salt_2026'): Promise<string> {
  const enc = new TextEncoder();
  const keyMaterial = await window.crypto.subtle.importKey(
    'raw',
    enc.encode(password),
    { name: 'PBKDF2' },
    false,
    ['deriveBits', 'deriveKey']
  );
  
  const saltBuffer = enc.encode(salt);
  const derivedBits = await window.crypto.subtle.deriveBits(
    {
      name: 'PBKDF2',
      salt: saltBuffer,
      iterations: 100000,
      hash: 'SHA-256'
    },
    keyMaterial,
    256
  );

  const hashArray = Array.from(new Uint8Array(derivedBits));
  return hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
}

// AES-GCM Encryption for Vault & Chat
export async function encryptData(secretText: string, secretKey: string = 'master_ca_key'): Promise<{ encrypted: string; iv: string }> {
  const enc = new TextEncoder();
  const iv = window.crypto.getRandomValues(new Uint8Array(12));
  
  const keyMaterial = await window.crypto.subtle.importKey(
    'raw',
    enc.encode(secretKey.padEnd(32, '0').slice(0, 32)),
    { name: 'AES-GCM' },
    false,
    ['encrypt']
  );

  const encrypted = await window.crypto.subtle.encrypt(
    { name: 'AES-GCM', iv },
    keyMaterial,
    enc.encode(secretText)
  );

  return {
    encrypted: btoa(String.fromCharCode(...new Uint8Array(encrypted))),
    iv: btoa(String.fromCharCode(...iv))
  };
}

export async function decryptData(encryptedBase64: string, ivBase64: string, secretKey: string = 'master_ca_key'): Promise<string> {
  try {
    const enc = new TextEncoder();
    const dec = new TextDecoder();
    
    const keyMaterial = await window.crypto.subtle.importKey(
      'raw',
      enc.encode(secretKey.padEnd(32, '0').slice(0, 32)),
      { name: 'AES-GCM' },
      false,
      ['decrypt']
    );

    const encryptedBuffer = Uint8Array.from(atob(encryptedBase64), c => c.charCodeAt(0));
    const iv = Uint8Array.from(atob(ivBase64), c => c.charCodeAt(0));

    const decrypted = await window.crypto.subtle.decrypt(
      { name: 'AES-GCM', iv },
      keyMaterial,
      encryptedBuffer
    );

    return dec.decode(decrypted);
  } catch (e) {
    return '[Decryption Failed / Invalid Key]';
  }
}
