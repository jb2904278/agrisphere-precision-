"""
ADDED (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
Password strength rules, applied wherever a password is set (admin creates
a user, a user changes their password). Login never applies them, so old
passwords keep working until they are changed.

  A password is accepted only if ALL of these hold:
  - 12 to 72 bytes long (72 is bcrypt's hard limit, counted in UTF-8 bytes).
  - Uses at least 3 of: lowercase, uppercase, digits, symbols.
  - Estimated entropy >= 60 bits. Entropy = length x log2(size of the
    character pool used), where the pool is the sum of the classes present
    (26 lower, 26 upper, 10 digits, 33 symbols; other Unicode counts as
    symbols). Repeated characters only count once per run, so "aaaa..."
    can't reach the target by length alone.
  - No character repeated 4+ times in a row ("aaaa", "1111").
  - No 4+ character ascending/descending sequence ("abcd", "4321", "qwer").
  - Not a common password, and doesn't contain the user's email name or a
    word from their full name (3+ letters), ignoring case.

  check_password(password, email=None, full_name=None) -> list of problems
  (empty = acceptable). validate_password(...) raises WeakPasswordError
  with that list.
"""
import math
import re
import string
from typing import List, Optional

from app.services.security import MAX_PASSWORD_BYTES

MIN_LENGTH = 12
MIN_CHARACTER_CLASSES = 3
MIN_ENTROPY_BITS = 60
MAX_REPEAT = 3        # "aaa" ok, "aaaa" not
SEQUENCE_LENGTH = 4

_POOLS = {"lowercase": 26, "uppercase": 26, "digits": 10, "symbols": 33}
_SEQUENCES = (
    string.ascii_lowercase,
    string.digits + "0",
    "qwertyuiop", "asdfghjkl", "zxcvbnm",
)
COMMON_PASSWORDS = frozenset({
    "password", "password1", "password123", "passw0rd", "p@ssw0rd", "p@ssword",
    "123456", "12345678", "123456789", "1234567890", "qwerty", "qwerty123",
    "qwertyuiop", "abc123", "letmein", "welcome", "welcome1", "admin", "admin123",
    "administrator", "iloveyou", "monkey", "dragon", "sunshine", "princess",
    "football", "baseball", "superman", "trustno1", "changeme", "default",
    "secret", "master", "login", "starwars", "whatever", "freedom", "shadow",
    "farmer", "farming", "harvest", "tractor", "irrigation", "agronomist",
    "corn", "wheat", "soybean", "summer", "winter", "spring", "autumn",
})


class WeakPasswordError(ValueError):
    def __init__(self, problems: List[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


def _classes(password: str) -> set:
    found = set()
    for ch in password:
        if ch.islower():
            found.add("lowercase")
        elif ch.isupper():
            found.add("uppercase")
        elif ch.isdigit():
            found.add("digits")
        else:
            found.add("symbols")
    return found


def estimate_entropy_bits(password: str) -> float:
    pool = sum(_POOLS[c] for c in _classes(password))
    if pool == 0:
        return 0.0
    effective_length = len(re.sub(r"(.)\1+", r"\1", password))   # collapse runs
    return effective_length * math.log2(pool)


def _has_sequence(lowered: str) -> bool:
    for seq in _SEQUENCES:
        for source in (seq, seq[::-1]):
            for i in range(len(source) - SEQUENCE_LENGTH + 1):
                if source[i:i + SEQUENCE_LENGTH] in lowered:
                    return True
    return False


def _personal_words(email: Optional[str], full_name: Optional[str]) -> List[str]:
    words = []
    if email:
        local = email.split("@", 1)[0]
        words += [local] + re.split(r"[^a-z0-9]+", local.lower())
    if full_name:
        words += re.split(r"[^\w]+", full_name.lower())
    return [w.lower() for w in words if len(w) >= 3]


def check_password(password: str, email: Optional[str] = None, full_name: Optional[str] = None) -> List[str]:
    problems = []
    lowered = password.lower()

    if len(password) < MIN_LENGTH:
        problems.append(f"must be at least {MIN_LENGTH} characters")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        problems.append(f"must be at most {MAX_PASSWORD_BYTES} bytes")
    if len(_classes(password)) < MIN_CHARACTER_CLASSES:
        problems.append(f"must use at least {MIN_CHARACTER_CLASSES} of: lowercase, uppercase, digits, symbols")
    if estimate_entropy_bits(password) < MIN_ENTROPY_BITS:
        problems.append(f"is too predictable (needs about {MIN_ENTROPY_BITS} bits of entropy; "
                        "make it longer or mix more character types)")
    if re.search(r"(.)\1{%d,}" % MAX_REPEAT, password):
        problems.append(f"must not repeat a character more than {MAX_REPEAT} times in a row")
    if _has_sequence(lowered):
        problems.append(f"must not contain a sequence like 'abcd', '1234' or 'qwer'")

    stripped = re.sub(r"[\W\d_]+$|^[\W\d_]+", "", lowered)   # "Password123!" -> "password"
    if lowered in COMMON_PASSWORDS or stripped in COMMON_PASSWORDS:
        problems.append("is a commonly used password")
    if any(word in lowered for word in _personal_words(email, full_name)):
        problems.append("must not contain your name or email")
    return problems


def validate_password(password: str, email: Optional[str] = None, full_name: Optional[str] = None) -> None:
    problems = check_password(password, email, full_name)
    if problems:
        raise WeakPasswordError(problems)
