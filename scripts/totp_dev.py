import base64, hmac, hashlib, struct, time, sys

# Usage: python scripts/totp_dev.py <BASE32_SECRET>
# Prints the current 6-digit code (RFC 6238). Development use only.
secret = sys.argv[1].upper()
key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
digest = hmac.new(key, struct.pack(">Q", int(time.time()) // 30), hashlib.sha1).digest()
offset = digest[-1] & 15
code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1000000
print("%06d" % code)
