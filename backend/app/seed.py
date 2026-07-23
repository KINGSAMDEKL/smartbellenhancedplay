"""
Seed the database with a realistic Tanzanian O-level day school:
            CIVE Secondary School

Grounded in real Tanzania (TIE/NECTA, MoEST) O-level rules:
  * Forms 1-4. Form 1-2 follow a broad COMMON curriculum (streams A/B/C).
    Form 3-4 are STREAMED by subject combination after the Form Two National
    Assessment: a SCIENCE class (compulsory core + Physics, Chemistry, Biology)
    and a BUSINESS class (compulsory core + Commerce, Book-keeping). Maths,
    English, Kiswahili, Civics, Biology stay compulsory for every stream.
  * 40-minute periods, English medium, 5 teaching days.
  * Assembly 07:30, short break, lunch, 9 teaching periods, ends 15:20.
  * Subjects allocated periods/week per TIE weighting (Maths/English/Kiswahili
    heaviest; sciences carry a weekly DOUBLE for practicals).
  * Teachers specialise in ~2 subjects, capped at the MoEST ~24-28 periods/week
    load, balanced so no teacher is overloaded and none sits idle.
  * Every staff member has a Tanzanian phone number and a default password.

Run:
    python -m app.seed          # create if empty
    python -m app.seed --reset  # drop & recreate everything
"""
from __future__ import annotations

import random
import sys
from datetime import time

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import engine, session_scope
from app.models.db_models import (
    BellSlot,
    Room,
    SchoolClass,
    Subject,
    TeachingAssignment,
    TimetableEntry,
    TimetableVersion,
    User,
    UserSettings,
)
from app.models.enums import BellPattern, PeriodKind, Role

# Demo-account password (overridable via SEED_DEFAULT_PASSWORD). Only ever used
# by the demo seed, which is blocked in production (AUTO_SEED must be false).
# Admins should change it on first login.
DEFAULT_PASSWORD = settings.SEED_DEFAULT_PASSWORD

# MoEST teaching-load guideline (recommended 24, hard cap 28) + daily cap.
MAX_TEACHER_PERIODS_PER_WEEK = 28
MAX_TEACHER_PERIODS_PER_DAY = 6

# ── Subjects (TIE/NECTA). is_core = compulsory for EVERY O-level student. ──
# Physics/Chemistry/Commerce/Book-keeping/ICT are OPTIONAL (stream subjects in
# Form 3-4); Biology, Maths, English, Kiswahili, Civics, Geography, History are
# compulsory core. The last four are non-academic timetable fillers.
SUBJECTS = [
    ("Basic Mathematics", "MATH", True),
    ("English Language",  "ENG",  True),
    ("Kiswahili",         "KIS",  True),
    ("Biology",           "BIO",  True),
    ("Geography",         "GEO",  True),
    ("History",           "HIST", True),
    ("Civics",            "CIV",  True),
    ("Physics",           "PHY",  False),
    ("Chemistry",         "CHEM", False),
    ("Commerce",          "COMM", False),
    ("Book Keeping",      "BK",   False),
    ("Computer Studies",  "ICT",  False),
    # Non-academic timetable fillers
    ("Religion",          "REL",   False),
    ("Self Study",        "SELF",  False),
    ("General Cleaning",  "CLEAN", False),
    ("Sports & Games",    "SPORT", False),
]

# ── Class roster (10 classes) ──────────────────────────────────
#   Form 1-2: broad common curriculum, streams A/B/C.
#   Form 3-4: streamed into Science and Business combinations.
CLASS_DEFS = [
    (1, "A"), (1, "B"), (1, "C"),
    (2, "A"), (2, "B"), (2, "C"),
    (3, "Science"), (3, "Business"),
    (4, "Science"), (4, "Business"),
]

# Subjects carrying a weekly DOUBLE period (practical / problem-solving).
DOUBLE_SUBJECTS = {"PHY", "CHEM", "BIO", "MATH", "ENG", "COMM", "BK"}


def class_label(form: int, stream: str) -> str:
    """'Form 1A' for lettered streams, 'Form 3 Science' for combination streams."""
    return f"Form {form}{stream}" if len(stream) == 1 else f"Form {form} {stream}"


def class_curriculum(form: int, stream: str) -> dict[str, int]:
    """Subject -> periods/week for a class, per TIE weighting and the stream.

    Form 1-2 take the full common set. Form 3 Science take PCB on top of the
    core (heavier sciences); Form 3 Business take Commerce + Book-keeping and
    keep compulsory Biology. Form 4 (NECTA candidates) trim one period per
    subject, leaving more room for revision/self-study.
    """
    if form in (1, 2):
        cur = {"MATH": 6, "ENG": 5, "KIS": 5, "PHY": 4, "CHEM": 4, "BIO": 4,
               "GEO": 3, "HIST": 3, "CIV": 3, "ICT": 1}            # 38
    elif stream == "Science":
        cur = {"MATH": 6, "ENG": 5, "KIS": 4, "CIV": 3, "GEO": 3,
               "PHY": 6, "CHEM": 6, "BIO": 5}                      # 38
    else:  # Business
        cur = {"MATH": 6, "ENG": 5, "KIS": 4, "CIV": 3, "GEO": 3,
               "HIST": 3, "BIO": 4, "COMM": 5, "BK": 5}            # 38
    if form == 4:
        cur = {k: max(2, v - 1) for k, v in cur.items()}
    return cur

# ── Staff: (username, title, full_name, role, [subject_codes], phone) ──
# Teachers specialise in ~2 subjects. The pool is sized so every subject has
# 2-6 qualified teachers, keeping each within the MoEST load cap.
STAFF = [
    ("admin",      "Mr",  "Samuel Kingsam",   Role.SYSTEM_ADMIN,    [],               "+255 754 100 001"),
    ("headmaster", "Dr",  "Grace Mwakalinga", Role.HEAD_MASTER,     ["CIV"],          "+255 754 100 002"),
    ("academic",   "Mr",  "Joseph Mahenge",   Role.ACADEMIC_MASTER, ["MATH"],         "+255 754 100 003"),
    ("mussa",      "Mr",  "Mussa Ally",       Role.TEACHER,         ["MATH", "PHY"],  "+255 754 100 004"),
    ("neema",      "Mrs", "Neema Shirima",    Role.CLASS_TEACHER,   ["ENG", "KIS"],   "+255 754 100 005"),
    ("baraka",     "Mr",  "Baraka Mushi",     Role.TEACHER,         ["CHEM", "BIO"],  "+255 754 100 006"),
    ("amina",      "Ms",  "Amina Juma",       Role.TEACHER,         ["GEO", "HIST"],  "+255 754 100 007"),
    ("daniel",     "Mr",  "Daniel Komba",     Role.CLASS_TEACHER,   ["BIO", "CHEM"],  "+255 754 100 008"),
    ("rehema",     "Mrs", "Rehema Mallya",    Role.TEACHER,         ["KIS", "CIV"],   "+255 754 100 009"),
    ("frank",      "Mr",  "Frank Nyerere",    Role.TEACHER,         ["ICT", "MATH"],  "+255 754 100 010"),
    ("judith",     "Ms",  "Judith Massawe",   Role.TEACHER,         ["COMM", "BK"],   "+255 754 100 011"),
    ("emmanuel",   "Mr",  "Emmanuel Lyimo",   Role.TEACHER,         ["PHY", "MATH"],  "+255 754 100 012"),
    ("happiness",  "Mrs", "Happiness Mtui",   Role.TEACHER,         ["ENG", "HIST"],  "+255 754 100 013"),
    ("zawadi",     "Ms",  "Zawadi Msangi",    Role.TEACHER,         ["GEO", "CIV"],   "+255 754 100 014"),
    ("juma",       "Mr",  "Juma Mwenda",      Role.TEACHER,         ["PHY", "MATH"],  "+255 754 100 015"),
    ("anna",       "Mrs", "Anna Kapinga",     Role.CLASS_TEACHER,   ["ENG", "KIS"],   "+255 754 100 016"),
    ("peter",      "Mr",  "Peter Mwakyusa",   Role.TEACHER,         ["CHEM", "BIO"],  "+255 754 100 017"),
    ("salma",      "Ms",  "Salma Hassan",     Role.TEACHER,         ["HIST", "GEO"],  "+255 754 100 018"),
    ("john",       "Mr",  "John Mchome",      Role.TEACHER,         ["MATH", "ICT"],  "+255 754 100 019"),
    ("grace",      "Mrs", "Grace Mlay",       Role.TEACHER,         ["BIO", "CHEM"],  "+255 754 100 020"),
    # Added to remove overload and back every subject (esp. Business + sciences)
    ("editha",     "Mrs", "Editha Sanga",     Role.TEACHER,         ["COMM", "BK"],   "+255 754 100 021"),
    ("godfrey",    "Mr",  "Godfrey Kessy",    Role.TEACHER,         ["PHY", "ICT"],   "+255 754 100 022"),
    ("lucy",       "Ms",  "Lucy Mwasele",     Role.TEACHER,         ["ENG", "KIS"],   "+255 754 100 023"),
    ("hamisi",     "Mr",  "Hamisi Said",      Role.TEACHER,         ["CHEM", "BIO"],  "+255 754 100 024"),
    ("doto",       "Ms",  "Doto Maganga",     Role.TEACHER,         ["GEO", "HIST"],  "+255 754 100 025"),
    ("editruda",   "Mrs", "Editruda Mrema",   Role.TEACHER,         ["KIS", "CIV"],   "+255 754 100 026"),
]

# ── The fixed public bell skeleton (school-wide clock) ──────────
BELL_SKELETON = [
    (1,  PeriodKind.ASSEMBLY,    "Assembly",    None, time(7, 30),  time(8, 0),   BellPattern.MELODY, True),
    (2,  PeriodKind.LESSON,      "Period 1",    1,    time(8, 0),   time(8, 40),  BellPattern.SINGLE, True),
    (3,  PeriodKind.LESSON,      "Period 2",    2,    time(8, 40),  time(9, 20),  BellPattern.SINGLE, True),
    (4,  PeriodKind.LESSON,      "Period 3",    3,    time(9, 20),  time(10, 0),  BellPattern.SINGLE, True),
    (5,  PeriodKind.LESSON,      "Period 4",    4,    time(10, 0),  time(10, 40), BellPattern.SINGLE, True),
    (6,  PeriodKind.SHORT_BREAK, "Short Break", None, time(10, 40), time(11, 0),  BellPattern.DOUBLE, True),
    (7,  PeriodKind.LESSON,      "Period 5",    5,    time(11, 0),  time(11, 40), BellPattern.SINGLE, True),
    (8,  PeriodKind.LESSON,      "Period 6",    6,    time(11, 40), time(12, 20), BellPattern.SINGLE, True),
    (9,  PeriodKind.LESSON,      "Period 7",    7,    time(12, 20), time(13, 0),  BellPattern.SINGLE, True),
    (10, PeriodKind.LUNCH,       "Lunch Break", None, time(13, 0),  time(14, 0),  BellPattern.LONG,   True),
    (11, PeriodKind.LESSON,      "Period 8",    8,    time(14, 0),  time(14, 40), BellPattern.SINGLE, True),
    (12, PeriodKind.LESSON,      "Period 9",    9,    time(14, 40), time(15, 20), BellPattern.SINGLE, True),
    (13, PeriodKind.END_OF_DAY,  "End of Day",  None, time(15, 20), time(15, 20), BellPattern.DOUBLE, True),
]


def reset_database() -> None:
    print("Dropping all tables...")
    Base.metadata.drop_all(engine)
    print("Creating all tables...")
    Base.metadata.create_all(engine)


def seed() -> None:
    Base.metadata.create_all(engine)
    db = session_scope()
    try:
        if db.scalar(select(User).limit(1)):
            print("Database already seeded. Use --reset to rebuild.")
            return

        # ── Subjects ─────────────────────────────────────────────
        subjects: dict[str, Subject] = {}
        for name, code, core in SUBJECTS:
            s = Subject(name=name, code=code, is_core=core)
            db.add(s)
            subjects[code] = s
        db.flush()

        # ── Rooms (one per class + specialised labs) ─────────────
        rooms: list[Room] = []
        for i in range(1, len(CLASS_DEFS) + 1):
            r = Room(name=f"Room {i}", is_lab=False, capacity=45)
            rooms.append(r)
            db.add(r)
        for lab in ("Physics Lab", "Chemistry Lab", "Biology Lab", "Computer Lab"):
            db.add(Room(name=lab, is_lab=True, capacity=40))
        db.flush()

        # ── Bell skeleton ────────────────────────────────────────
        for seq, kind, label, pnum, start, end, pattern, rings in BELL_SKELETON:
            db.add(BellSlot(
                sequence=seq, kind=kind, label=label, period_number=pnum,
                start_time=start, end_time=end, ring_pattern=pattern, rings=rings,
            ))
        db.flush()

        # ── Staff / users ────────────────────────────────────────
        users: dict[str, User] = {}
        for username, title, full_name, role, _subj, phone in STAFF:
            u = User(
                username=username,
                email=f"{username}@kingsam.ac.tz",
                password_hash=hash_password(DEFAULT_PASSWORD),
                title=title,
                full_name=full_name,
                role=role,
                phone=phone,
            )
            u.settings = UserSettings(theme="dark")
            db.add(u)
            users[username] = u
        db.flush()

        # ── Classes (Form 1-2 streams A/B/C; Form 3-4 Science/Business) ──
        classes: list[SchoolClass] = []
        teacher_pool = [u for u in users.values()
                        if u.role in (Role.CLASS_TEACHER, Role.TEACHER)]
        for i, (form, stream) in enumerate(CLASS_DEFS):
            ct = teacher_pool[i % len(teacher_pool)]
            c = SchoolClass(
                form_level=form, stream=stream, name=class_label(form, stream),
                room_id=rooms[i].id if i < len(rooms) else None,
                class_teacher_id=ct.id,
            )
            classes.append(c)
            db.add(c)
        db.flush()

        # ── Teaching assignments (load-balanced) ─────────────────
        # subject code -> qualified teachers
        subj_teachers: dict[str, list[User]] = {code: [] for code in subjects}
        for username, _t, _f, _r, codes, _p in STAFF:
            for code in codes:
                subj_teachers[code].append(users[username])

        teacher_load: dict[int, int] = {u.id: 0 for u in users.values()}

        def pick_teacher(code: str, periods: int) -> User | None:
            pool = subj_teachers.get(code) or []
            if not pool:
                return None
            pool = sorted(pool, key=lambda u: teacher_load[u.id])
            for t in pool:
                if teacher_load[t.id] + periods <= MAX_TEACHER_PERIODS_PER_WEEK:
                    teacher_load[t.id] += periods
                    return t
            t = pool[0]            # everyone near cap → least-loaded anyway
            teacher_load[t.id] += periods
            return t

        # class_id -> {code -> teacher_id}
        class_subject_teacher: dict[int, dict[str, int]] = {}
        for c in classes:
            cur = class_curriculum(c.form_level, c.stream)
            class_subject_teacher[c.id] = {}
            for code, periods in cur.items():
                t = pick_teacher(code, periods)
                if t is None:
                    continue
                class_subject_teacher[c.id][code] = t.id
                db.add(TeachingAssignment(
                    teacher_id=t.id, subject_id=subjects[code].id, class_id=c.id,
                ))
        db.flush()

        # ── Base timetable (version 1) ───────────────────────────
        version = TimetableVersion(
            version=1, label="Term 1 2026", is_active=True,
            created_by=users["academic"].id,
            notes="Auto-generated base timetable for CIVE Secondary School.",
        )
        db.add(version)
        _build_base_timetable(db, classes, subjects, class_subject_teacher)
        db.commit()
        _print_summary(db, teacher_load, users)
    finally:
        db.close()


def _build_base_timetable(db, classes, subjects, class_subject_teacher) -> None:
    """Conflict-aware weekly timetable per Tanzania MoEST/TIE rules.

    Per class it lays its OWN curriculum (Form 1-2 common; Form 3-4 Science or
    Business). Rules enforced:
      * Fixed slots: Wed P4 = Religion, Fri P5 = General Cleaning, Fri P6 = Sports.
      * Lessons Mon-Thu P1-P9, Fri P1-P4 (afternoon Fri = cleaning/sports).
      * One DOUBLE period (two consecutive) for practical/heavy subjects.
      * A subject appears at most twice a day; a teacher is never double-booked
        across classes and never exceeds the daily cap.
      * Any unfilled slot becomes Self Study (no blanks) — Form 4 gets more,
        matching NECTA revision practice.
    """
    rel = subjects.get("REL")
    self_ = subjects.get("SELF")
    clean = subjects.get("CLEAN")
    sport = subjects.get("SPORT")

    teacher_busy: set = set()              # (teacher_id, weekday, period)
    teacher_daily: dict = {}               # (teacher_id, weekday) -> count

    def add_entry(c, wd, p, subj, teacher_id):
        db.add(TimetableEntry(version=1, is_active=True, class_id=c.id, weekday=wd,
            period_number=p, subject_id=subj.id, teacher_id=teacher_id, room_id=c.room_id))

    for c in classes:
        random.seed(c.id * 17 + 3)
        cur = class_curriculum(c.form_level, c.stream)
        cst = class_subject_teacher.get(c.id, {})

        # Available academic slots (skip Wed P4; Fri only P1-P4).
        slots = []
        for wd in range(5):
            max_p = 4 if wd == 4 else 9
            for p in range(1, max_p + 1):
                if wd == 2 and p == 4:      # Wed P4 reserved for Religion
                    continue
                slots.append((wd, p))
        filled: set = set()
        subj_day: dict = {}                # (code, weekday) -> count

        # Fixed non-academic slots
        if rel:
            add_entry(c, 2, 4, rel, None); filled.add((2, 4))
        if clean:
            add_entry(c, 4, 5, clean, None); filled.add((4, 5))
        if sport:
            add_entry(c, 4, 6, sport, None); filled.add((4, 6))

        # Build the period demand list for this class.
        pool: list[str] = []
        for code, n in cur.items():
            pool.extend([code] * n)

        # 1) Place one DOUBLE for each eligible subject that has >=2 periods.
        for code in [x for x in DOUBLE_SUBJECTS if x in cur and cur[x] >= 2]:
            subj = subjects.get(code)
            tid = cst.get(code)
            if not subj or tid is None:
                continue
            placed = False
            for wd in range(4):            # no doubles on Friday
                for p in range(1, 9):
                    a, b = (wd, p), (wd, p + 1)
                    if a in filled or b in filled or (wd, p + 1) not in slots:
                        continue
                    if (tid, wd, p) in teacher_busy or (tid, wd, p + 1) in teacher_busy:
                        continue
                    if teacher_daily.get((tid, wd), 0) > MAX_TEACHER_PERIODS_PER_DAY - 2:
                        continue
                    for pp in (p, p + 1):
                        add_entry(c, wd, pp, subj, tid)
                        teacher_busy.add((tid, wd, pp)); filled.add((wd, pp))
                    teacher_daily[(tid, wd)] = teacher_daily.get((tid, wd), 0) + 2
                    subj_day[(code, wd)] = subj_day.get((code, wd), 0) + 2
                    pool.remove(code); pool.remove(code)
                    placed = True
                    break
                if placed:
                    break

        # 2) Fill remaining academic slots with single periods.
        random.shuffle(pool)
        for wd, p in sorted(s for s in slots if s not in filled):
            chosen = None
            for i, code in enumerate(pool):
                subj = subjects.get(code)
                tid = cst.get(code)
                if not subj or tid is None:
                    continue
                if (tid, wd, p) in teacher_busy:
                    continue
                if teacher_daily.get((tid, wd), 0) >= MAX_TEACHER_PERIODS_PER_DAY:
                    continue
                if subj_day.get((code, wd), 0) >= 2:
                    continue
                chosen = (i, code, subj, tid)
                break
            if chosen:
                i, code, subj, tid = chosen
                add_entry(c, wd, p, subj, tid)
                teacher_busy.add((tid, wd, p)); filled.add((wd, p))
                teacher_daily[(tid, wd)] = teacher_daily.get((tid, wd), 0) + 1
                subj_day[(code, wd)] = subj_day.get((code, wd), 0) + 1
                pool.pop(i)
            elif self_:
                add_entry(c, wd, p, self_, None); filled.add((wd, p))


def _print_summary(db, teacher_load=None, users=None) -> None:
    from app.models.db_models import SchoolClass as SC

    print("\n" + "=" * 60)
    print("  CIVE Secondary School — seed complete")
    print("=" * 60)
    print(f"  Users:        {len(db.scalars(select(User)).all())}")
    print(f"  Classes:      {len(db.scalars(select(SC)).all())}")
    print(f"  Subjects:     {len(db.scalars(select(Subject)).all())}")
    print(f"  Bell slots:   {len(db.scalars(select(BellSlot)).all())}")
    print(f"  Assignments:  {len(db.scalars(select(TeachingAssignment)).all())}")
    print(f"  Timetable:    {len(db.scalars(select(TimetableEntry)).all())} entries")
    print("-" * 60)
    print("  Classes:")
    for c in db.scalars(select(SC).order_by(SC.form_level, SC.stream)).all():
        print(f"    {c.name}")
    if teacher_load and users:
        print("-" * 60)
        print("  Teacher weekly load (periods/week, cap %d):" % MAX_TEACHER_PERIODS_PER_WEEK)
        id_to_user = {u.id: u for u in users.values()}
        for uid, load in sorted(teacher_load.items(), key=lambda kv: -kv[1]):
            u = id_to_user.get(uid)
            if u and load:
                print(f"    {u.display_name:<22} {load:>2} periods")
    print("-" * 60)
    print("  Login accounts (password: %s):" % DEFAULT_PASSWORD)
    for u in db.scalars(select(User)).all():
        print(f"    {u.username:<11} {u.role.value:<16} {u.display_name}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    if "--reset" in sys.argv:
        reset_database()
    seed()
