import json


class conceptRepository:
    """The concepts of a being in SQLite. A concept is knowledge: a top (the being's own word), a content
    that is built up and changed, and links to the records it rests on (many to many). A concept carries
    no valence and no intensity; what was felt is reached through the linked records.

    A word the being names once is a candidate. It becomes a concept when the being names it again on a
    later night. Every content a concept has had is kept, with its time."""

    schema = [
        """CREATE TABLE IF NOT EXISTS concepts (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             beingId INTEGER NOT NULL,
             top TEXT NOT NULL,
             forms TEXT NOT NULL DEFAULT '{}',
             content TEXT NOT NULL DEFAULT '',
             vector TEXT NOT NULL DEFAULT '[]',
             state TEXT NOT NULL DEFAULT 'candidate',
             nights INTEGER NOT NULL DEFAULT 1,
             namedAt REAL NOT NULL,
             lastNamedAt REAL NOT NULL,
             becameAt REAL NOT NULL DEFAULT 0
           )""",
        """CREATE TABLE IF NOT EXISTS conceptLinks (
             conceptId INTEGER NOT NULL,
             recordId TEXT NOT NULL,
             linkedAt REAL NOT NULL,
             PRIMARY KEY (conceptId, recordId)
           )""",
        """CREATE TABLE IF NOT EXISTS conceptContents (
             conceptId INTEGER NOT NULL,
             at REAL NOT NULL,
             content TEXT NOT NULL,
             restsOn INTEGER NOT NULL
           )""",
    ]

    def __init__(self, database):
        self.database = database
        database.ensureSchema("concepts", self.schema)

    def all(self, beingId):
        return [self._row(row) for row in self.database.read("SELECT * FROM concepts WHERE beingId = ? ORDER BY id", (beingId,))]

    def add(self, beingId, top, vector, at):
        self.database.write(
            "INSERT INTO concepts (beingId, top, forms, vector, namedAt, lastNamedAt) VALUES (?, ?, ?, ?, ?, ?)",
            (beingId, top, json.dumps({top: 1}, ensure_ascii=False), json.dumps(vector), at, at))

    def named(self, concept, form, at, becomes):
        forms = dict(concept["forms"])
        forms[form] = forms.get(form, 0) + 1
        top = max(forms, key=lambda key: forms[key])
        self.database.write(
            "UPDATE concepts SET top = ?, forms = ?, nights = nights + 1, lastNamedAt = ?, state = ?, becameAt = ? WHERE id = ?",
            (top, json.dumps(forms, ensure_ascii=False), at, "concept" if becomes else concept["state"],
             at if becomes and not concept["becameAt"] else concept["becameAt"], concept["id"]))

    def seen(self, concept, form, at):
        """Awake: the word came in one more thought. Its forms are counted; the most used one is the top."""
        forms = dict(concept["forms"])
        forms[form] = forms.get(form, 0) + 1
        top = max(forms, key=lambda key: forms[key])
        self.database.write("UPDATE concepts SET top = ?, forms = ?, lastNamedAt = ? WHERE id = ?",
                            (top, json.dumps(forms, ensure_ascii=False), at, concept["id"]))

    def settle(self, concept, at):
        self.database.write("UPDATE concepts SET state = 'concept', becameAt = ? WHERE id = ?", (at, concept["id"]))

    def linkTimes(self, conceptId):
        return [(row["recordId"], row["linkedAt"]) for row in self.database.read(
            "SELECT recordId, linkedAt FROM conceptLinks WHERE conceptId = ? ORDER BY linkedAt", (conceptId,))]

    def absorb(self, concept, word):
        """A candidate that turned out to be another word for a concept: it becomes one of its forms."""
        forms = dict(concept["forms"])
        for form, count in word["forms"].items():
            forms[form] = forms.get(form, 0) + count
        concept["forms"] = forms
        self.database.write("UPDATE concepts SET forms = ? WHERE id = ?", (json.dumps(forms, ensure_ascii=False), concept["id"]))
        self.database.write("DELETE FROM concepts WHERE id = ?", (word["id"],))

    def link(self, conceptId, recordId, at):
        self.database.write("INSERT OR IGNORE INTO conceptLinks (conceptId, recordId, linkedAt) VALUES (?, ?, ?)",
                            (conceptId, recordId, at))

    def links(self, conceptId):
        return [row["recordId"] for row in self.database.read("SELECT recordId FROM conceptLinks WHERE conceptId = ?", (conceptId,))]

    def conceptsOf(self, recordId):
        return [row["conceptId"] for row in self.database.read("SELECT conceptId FROM conceptLinks WHERE recordId = ?", (recordId,))]

    def dropLinksTo(self, recordIds):
        for recordId in recordIds:
            self.database.write("DELETE FROM conceptLinks WHERE recordId = ?", (recordId,))

    def setContent(self, conceptId, content, at, restsOn):
        self.database.write("UPDATE concepts SET content = ? WHERE id = ?", (content, conceptId))
        self.database.write("INSERT INTO conceptContents (conceptId, at, content, restsOn) VALUES (?, ?, ?, ?)",
                            (conceptId, at, content, restsOn))

    def contents(self, conceptId):
        return [(row["at"], row["content"], row["restsOn"]) for row in
                self.database.read("SELECT at, content, restsOn FROM conceptContents WHERE conceptId = ? ORDER BY at", (conceptId,))]

    @staticmethod
    def _row(row):
        concept = dict(row)
        concept["forms"] = json.loads(concept["forms"])
        concept["vector"] = json.loads(concept["vector"])
        return concept
