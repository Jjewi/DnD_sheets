from anyio import CapacityLimiter, to_thread
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher


class LegacyBcrypt(BcryptHasher):
    def verify(self, password: str | bytes, hash: str | bytes) -> bool:
        # Passlib used only the first 72 bytes. Argon2 receives the full password.
        raw = password.encode() if isinstance(password, str) else password
        return super().verify(raw[:72], hash)


_passwords = PasswordHash((Argon2Hasher(), LegacyBcrypt()))
# Argon2id uses 64 MiB per operation with the current defaults.
_workers = CapacityLimiter(4)


async def hash_password(password: str) -> str:
    return await to_thread.run_sync(_passwords.hash, password, limiter=_workers)


async def verify_and_update(password: str, stored: str) -> tuple[bool, str | None]:
    try:
        return await to_thread.run_sync(
            _passwords.verify_and_update, password, stored, limiter=_workers
        )
    except (UnknownHashError, HashVerificationError):
        return False, None
