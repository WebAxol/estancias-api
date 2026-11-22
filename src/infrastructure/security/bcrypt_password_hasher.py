import bcrypt

from src.domain.ports.password_hasher import PasswordHasher

# bcrypt only reads the first 72 bytes, and newer versions reject longer input.
_MAX_BYTES = 72


class BcryptPasswordHasher(PasswordHasher):
    def __init__(self, rounds: int = 12) -> None:
        self._rounds = rounds

    def verify(self, plain_password: str, password_hash: str) -> bool:
        try:
            return bcrypt.checkpw(
                plain_password.encode()[:_MAX_BYTES], password_hash.encode()
            )
        except ValueError:
            return False

    def hash(self, plain_password: str) -> str:
        salt = bcrypt.gensalt(rounds=self._rounds)
        return bcrypt.hashpw(plain_password.encode()[:_MAX_BYTES], salt).decode()
