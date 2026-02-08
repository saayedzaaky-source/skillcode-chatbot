import oracledb
import logging
import os
import re
from datetime import datetime
from src.config import DB_USER, DB_PASSWORD, DB_DSN, DB_CLIENT_DIR, DB_WALLET_PATH, DB_WALLET_PASSWORD, DATABASE_URL

# Optional PostgreSQL support
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_POSTGRES = True
except ImportError:
    HAS_POSTGRES = False

logger = logging.getLogger(__name__)

class Database:
    def __init__(self):
        """Initialize connection and ensure tables exist"""
        self.user = DB_USER
        self.password = DB_PASSWORD
        self.dsn = DB_DSN
        self.client_dir = DB_CLIENT_DIR
        self.wallet_path = DB_WALLET_PATH
        self.wallet_password = DB_WALLET_PASSWORD
        self.db_url = DATABASE_URL
        
        # Determine DB Type
        if self.db_url and self.db_url.startswith('postgres'):
            self.db_type = 'postgres'
            logger.info("Using PostgreSQL Database (Cloud Mode)")
        else:
            self.db_type = 'oracle'
            logger.info("Using Oracle Database (Local Mode)")
            
        try:
            if self.db_type == 'oracle':
                # Initialize Oracle client if lib_dir is provided (Thick mode)
                if self.client_dir and os.path.exists(self.client_dir):
                    try:
                        oracledb.init_oracle_client(lib_dir=self.client_dir)
                        logger.info("Using Oracle Thick mode")
                    except Exception as e:
                        logger.warning(f"Failed to init Thick mode: {e}. Falling back to Thin mode.")
                else:
                    logger.info("Using Oracle Thin mode")
            
            # Test connection
            self.test_connection()
            # Initialize schema
            self.init_db()
        except Exception as e:
            logger.error(f"Database initialization error: {e}")

    def get_connection(self):
        """Get a fresh connection based on db_type"""
        if self.db_type == 'postgres':
            if not HAS_POSTGRES:
                raise ImportError("psycopg2 is required for PostgreSQL. Run 'pip install psycopg2-binary'")
            return psycopg2.connect(self.db_url)
        else:
            # Oracle connection
            if self.wallet_path and os.path.exists(self.wallet_path):
                return oracledb.connect(
                    user=self.user,
                    password=self.password,
                    dsn=self.dsn,
                    wallet_location=self.wallet_path,
                    wallet_password=self.wallet_password
                )
            else:
                return oracledb.connect(
                    user=self.user,
                    password=self.password,
                    dsn=self.dsn
                )

    def _get_placeholder(self, index=1, name=None):
        """Return correct placeholder for DB type"""
        if self.db_type == 'postgres':
            return '%s'
        return f":{name}" if name else f":{index}"

    def _read_clob(self, value):
        """Read CLOB correctly for Oracle, return string for PG"""
        if self.db_type == 'oracle' and hasattr(value, 'read'):
            return value.read()
        return str(value) if value is not None else ""

    def test_connection(self):
        """Simple test to verify connection"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT sysdate FROM dual")
            logger.info("✅ Oracle Connection Verified")
        finally:
            conn.close()

    def init_db(self):
        """Ensure all required tables and sequences exist for both Oracle and PG"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            if self.db_type == 'oracle':
                # --- ORACLE SCHEMA ---
                # 1. MY_LIBRARY
                try:
                    cursor.execute("SELECT 1 FROM MY_LIBRARY WHERE ROWNUM = 1")
                    logger.info("✅ Table MY_LIBRARY exists")
                except oracledb.DatabaseError:
                    cursor.execute("""
                        CREATE TABLE MY_LIBRARY (
                            BOOK_ID NUMBER PRIMARY KEY,
                            BOOK_TITLE VARCHAR2(500),
                            FILE_PATH VARCHAR2(1000),
                            BOOK_CONTENT CLOB,
                            CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        )
                    """)
                    try: cursor.execute("CREATE SEQUENCE library_seq START WITH 1 INCREMENT BY 1")
                    except: pass

                # 2. USERS
                try:
                    cursor.execute("SELECT 1 FROM USERS WHERE ROWNUM = 1")
                    logger.info("✅ Table USERS exists")
                except oracledb.DatabaseError:
                    cursor.execute("""
                        CREATE TABLE USERS (
                            ID NUMBER PRIMARY KEY,
                            EMAIL VARCHAR2(255) UNIQUE,
                            PASSWORD_HASH VARCHAR2(255),
                            CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        )
                    """)
                    try: cursor.execute("CREATE SEQUENCE users_seq START WITH 1 INCREMENT BY 1")
                    except: pass

                # 3. CONVERSATIONS
                try:
                    cursor.execute("SELECT 1 FROM CONVERSATIONS WHERE ROWNUM = 1")
                except oracledb.DatabaseError:
                    cursor.execute("""
                        CREATE TABLE CONVERSATIONS (
                            ID NUMBER PRIMARY KEY,
                            USER_ID NUMBER REFERENCES USERS(ID),
                            ASSISTANT_TYPE VARCHAR2(50),
                            USER_MESSAGE CLOB,
                            AI_RESPONSE CLOB,
                            CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        )
                    """)
                    try: cursor.execute("CREATE SEQUENCE CONVERSATION_SEQ START WITH 1 INCREMENT BY 1")
                    except: pass
            else:
                # --- POSTGRES SCHEMA ---
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS USERS (
                        ID SERIAL PRIMARY KEY,
                        EMAIL VARCHAR(255) UNIQUE,
                        PASSWORD_HASH VARCHAR(255),
                        CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE IF NOT EXISTS MY_LIBRARY (
                        BOOK_ID SERIAL PRIMARY KEY,
                        BOOK_TITLE VARCHAR(500),
                        FILE_PATH VARCHAR(1000),
                        BOOK_CONTENT TEXT,
                        CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE IF NOT EXISTS CONVERSATIONS (
                        ID SERIAL PRIMARY KEY,
                        USER_ID INTEGER REFERENCES USERS(ID),
                        ASSISTANT_TYPE VARCHAR(50),
                        USER_MESSAGE TEXT,
                        AI_RESPONSE TEXT,
                        CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)

            conn.commit()
            logger.info(f"✅ Database schema initialized for {self.db_type}")
        except Exception as e:
            logger.error(f"Schema initialization failed: {e}")
        finally:
            conn.close()

    # --- USER MANAGEMENT ---

    def get_user_by_email(self, email):
        """Fetch user by email (without password for general lookups)"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            p1 = self._get_placeholder(1, "1")
            cursor.execute(f"SELECT ID, EMAIL FROM USERS WHERE LOWER(EMAIL) = LOWER({p1})", (email,))
            row = cursor.fetchone()
            if row:
                return {'id': row[0], 'email': row[1]}
            return None
        finally:
            conn.close()

    def get_user_with_password(self, email):
        """Fetch user by email including password hash for authentication"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            p1 = self._get_placeholder(1, "1")
            cursor.execute(f"SELECT ID, EMAIL, PASSWORD_HASH FROM USERS WHERE LOWER(EMAIL) = LOWER({p1})", (email,))
            row = cursor.fetchone()
            if row:
                return {'id': row[0], 'email': row[1], 'password_hash': row[2]}
            return None
        finally:
            conn.close()

    def get_user_by_id(self, user_id):
        """Fetch user by ID"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            p1 = self._get_placeholder(1, "1")
            cursor.execute(f"SELECT ID, EMAIL FROM USERS WHERE ID = {p1}", (user_id,))
            row = cursor.fetchone()
            if row:
                return {'id': row[0], 'email': row[1]}
            return None
        finally:
            conn.close()

    def create_user(self, email, password_hash=None):
        """Register a new user with optional hashed password"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            p1 = self._get_placeholder(1, "1")
            p2 = self._get_placeholder(2, "2")
            p3 = self._get_placeholder(3, "3")
            
            if self.db_type == 'oracle':
                next_id = cursor.execute("SELECT users_seq.NEXTVAL FROM dual").fetchone()[0]
                cursor.execute(
                    f"INSERT INTO USERS (ID, EMAIL, PASSWORD_HASH) VALUES ({p1}, {p2}, {p3})",
                    (next_id, email, password_hash)
                )
            else:
                cursor.execute(
                    f"INSERT INTO USERS (EMAIL, PASSWORD_HASH) VALUES ({p1}, {p2}) RETURNING ID",
                    (email, password_hash)
                )
                next_id = cursor.fetchone()[0]
            
            conn.commit()
            return next_id
        finally:
            conn.close()

    def email_exists(self, email):
        """Check if an email is already registered"""
        return self.get_user_by_email(email) is not None

    # --- BOOK MANAGEMENT ---

    def add_book(self, title, file_path, content):
        """Add or update a book in the library"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            p1 = self._get_placeholder(1, "1")
            p2 = self._get_placeholder(2, "2")
            p3 = self._get_placeholder(3, "3")
            
            # Check for duplicate
            cursor.execute(f"SELECT count(*) FROM MY_LIBRARY WHERE BOOK_TITLE = {p1}", (title,))
            if cursor.fetchone()[0] > 0:
                # Update existing
                if self.db_type == 'oracle':
                    text_clob = cursor.var(oracledb.DB_TYPE_CLOB)
                    text_clob.setvalue(0, content)
                    cursor.execute(
                        f"UPDATE MY_LIBRARY SET BOOK_CONTENT = {p1}, FILE_PATH = {p2} WHERE BOOK_TITLE = {p3}",
                        (text_clob, file_path, title)
                    )
                else:
                    cursor.execute(
                        f"UPDATE MY_LIBRARY SET BOOK_CONTENT = {p1}, FILE_PATH = {p2} WHERE BOOK_TITLE = {p3}",
                        (content, file_path, title)
                    )
                conn.commit()
                return False  # Existing
            
            # Insert new
            if self.db_type == 'oracle':
                text_clob = cursor.var(oracledb.DB_TYPE_CLOB)
                text_clob.setvalue(0, content)
                cursor.execute(
                    f"INSERT INTO MY_LIBRARY (BOOK_ID, BOOK_TITLE, FILE_PATH, BOOK_CONTENT) VALUES (library_seq.NEXTVAL, {p1}, {p2}, {p3})",
                    (title, file_path, text_clob)
                )
            else:
                cursor.execute(
                    f"INSERT INTO MY_LIBRARY (BOOK_TITLE, FILE_PATH, BOOK_CONTENT) VALUES ({p1}, {p2}, {p3})",
                    (title, file_path, content)
                )
            conn.commit()
            return True
        finally:
            conn.close()

    def get_all_books(self):
        """Fetch all books metadata"""
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT BOOK_ID, BOOK_TITLE FROM MY_LIBRARY ORDER BY BOOK_TITLE")
            return [{'id': row[0], 'title': row[1]} for row in cursor.fetchall()]
        finally:
            conn.close()

    def search_relevant_books(self, query, limit=5, subject_filter=None):
        """Search for relevant books using smart keyword matching and snippet extraction"""
        from src.ocr_utils import normalize_arabic
        
        conn = self.get_connection()
        try:
            cursor = conn.cursor()
            
            # Normalize query to match ingestion (important for Arabic)
            norm_query = normalize_arabic(query.lower())
            
            # Clean and split query into keywords (ignore very short words)
            keywords = [w.strip() for w in norm_query.split() if len(w) > 2]
            if not keywords:
                keywords = [norm_query]
            
            # Use the longest keyword for the SQL LIKE filter
            main_keyword = sorted(keywords, key=len, reverse=True)[0]
            sql_filter = f"%{main_keyword}%"
            
            # Define subject keywords - EXHAUSTIVE LIST
            subjects = {
                'Arabic': ['عربي', 'لغة', 'نحو', 'صرف', 'بلاء', 'arabic', 'قصة', 'نصوص', 'اسم', 'فعل', 'حرف', 'اعراب', 'كان', 'ان ', 'مبتدأ', 'خبر'],
                'Math': ['رياضيات', 'حساب', 'جبر', 'هندسة', 'مثلثات', 'تفاضل', 'تكامل', 'احصاء', 'math', 'algebra', 'geometry', 'calc', 'shapes', 'numbers'],
                'Science': ['علوم', 'فيزياء', 'كيمياء', 'احياء', 'ذرة', 'خلية', 'كون', 'نبات', 'حيوان', 'science', 'physics', 'chemistry', 'biology', 'matter', 'energy'],
                'English': ['english', 'grammar', 'vocabulary', 'connect', 'hello', 'letters', 'alphabet'],
                'Islamic': ['دين', 'اسلام', 'قرآن', 'حديث', 'فقيه', 'صحابة', 'سيرة', 'islamic', 'religion'],
                'Social': ['دراسات', 'تاريخ', 'جغرافيا', 'مصر', 'خريطة', 'ثورة', 'مناخ', 'social', 'history', 'geography']
            }

            # Map detected subject to mandatory title patterns and exclusion patterns
            subject_constraints = {
                'Arabic': {
                    'include': ["%arabic%", "%عربي%"],
                    'exclude': ["%math%", "%رياضيات%", "%english%", "%science%", "%social%", "%دراسات%", "%علوم%", "%islamic%", "%دين%"]
                },
                'Math': {
                    'include': ["%math%", "%رياضيات%"],
                    'exclude': ["%arabic%", "%عربي%", "%english%", "%science%", "%social%", "%دراسات%", "%علوم%", "%islamic%", "%دين%"]
                },
                'Science': {
                    'include': ["%science%", "%علوم%"],
                    'exclude': ["%math%", "%رياضيات%", "%arabic%", "%عربي%", "%english%", "%islamic%"]
                },
                'English': {
                    'include': ["%english%"],
                    'exclude': ["%arabic%", "%عربي%", "%math%", "%رياضيات%", "%science%", "%social%", "%islamic%"]
                },
                'Social': {
                    'include': ["%social%", "%دراسات%", "%geography%", "%history%", "%جغرافيا%", "%تاريخ%"],
                    'exclude': ["%math%", "%رياضيات%", "%arabic%", "%عربي%"]
                },
                'Islamic': {
                    'include': ["%islamic%", "%دين%", "%اسلام%"],
                    'exclude': ["%math%", "%رياضيات%", "%science%", "%social%", "%english%"]
                }
            }

            # Detect subject priority from query or filter
            detected_subjects = []
            
            # Split filter if it's multiple (comma separated)
            filters = [f.strip() for f in subject_filter.split(',')] if subject_filter else []
            
            # 1. Check if filters are specific file/book titles
            pdf_filters = [f for f in filters if f.lower().endswith('.pdf')]
            
            if pdf_filters:
                # Handle specific books search (potentially multiple)
                placeholders = ', '.join([self._get_placeholder(i+1, f'f{i}') for i in range(len(pdf_filters))])
                params = {f'f{i}': f for i, f in enumerate(pdf_filters)}
                
                pq = self._get_placeholder(len(pdf_filters)+1, "q")
                pl = self._get_placeholder(len(pdf_filters)+2, "l")
                
                params['q'] = sql_filter
                params['l'] = limit
                
                if self.db_type == 'oracle':
                    sql = f"""
                        SELECT * FROM (
                            SELECT BOOK_TITLE, BOOK_CONTENT
                            FROM MY_LIBRARY 
                            WHERE BOOK_TITLE IN ({placeholders})
                              AND (LOWER(BOOK_TITLE) LIKE {pq} OR LOWER(BOOK_CONTENT) LIKE {pq} OR {pq} IS NULL)
                        ) WHERE ROWNUM <= {pl}
                    """
                else:
                    sql = f"""
                        SELECT BOOK_TITLE, BOOK_CONTENT
                        FROM MY_LIBRARY 
                        WHERE BOOK_TITLE IN ({placeholders})
                          AND (LOWER(BOOK_TITLE) LIKE {pq} OR LOWER(BOOK_CONTENT) LIKE {pq} OR {pq} IS NULL)
                        LIMIT {pl}
                    """
                
                # psycopg2 handles dict params differently, but we use positional for consistency here
                param_values = list(params.values())
                cursor.execute(sql, param_values)
            else:
                # 2. Detect subjects from multiple filters or query
                search_terms = filters if filters else [norm_query]
                
                # ... [Keep subject detection logic same] ...
                for term in search_terms:
                    term_norm = term.lower()
                    if any(k in term_norm for k in ['مصر', 'دراسات', 'جغرافيا', 'تاريخ', 'ثورة', 'social', 'studies']):
                        if 'Social' not in detected_subjects: detected_subjects.append('Social')
                    
                    for subj, keywords_list in subjects.items():
                        if any(k in term_norm for k in keywords_list) or subj.lower() in term_norm:
                            if subj not in detected_subjects: detected_subjects.append(subj)
                
                # Build SQL based on strict mutations
                title_filter = "1=1"
                if detected_subjects:
                    total_inc_part = []
                    total_exc_part = []
                    for subj in detected_subjects:
                        if subj in subject_constraints:
                            constraints = subject_constraints[subj]
                            total_inc_part.extend([f"LOWER(BOOK_TITLE) LIKE '{p}'" for p in constraints['include']])
                            total_exc_part.extend([f"LOWER(BOOK_TITLE) NOT LIKE '{p}'" for p in constraints['exclude']])
                    inc_clause = "(" + " OR ".join(total_inc_part) + ")" if total_inc_part else "(1=1)"
                    exc_clause = "(" + " AND ".join(total_exc_part) + ")" if total_exc_part else "(1=1)"
                    title_filter = f"{inc_clause} AND {exc_clause}"
                    
                    level_clause = ""
                    for term in search_terms:
                        if 'primary' in term.lower():
                            level_num = ''.join(filter(str.isdigit, term))
                            if level_num:
                                level_clause = f" AND LOWER(BOOK_TITLE) LIKE '%prim{level_num}%'"
                                break
                    title_filter += level_clause
                elif subject_filter:
                    if 'primary' in subject_filter.lower():
                        level_num = ''.join(filter(str.isdigit, subject_filter))
                        if level_num:
                            title_filter = f"LOWER(BOOK_TITLE) LIKE '%prim{level_num}%'"

                pq = self._get_placeholder(1, "q")
                pl = self._get_placeholder(2, "l")
                
                if self.db_type == 'oracle':
                    sql = f"""
                        SELECT * FROM (
                            SELECT BOOK_TITLE, BOOK_CONTENT
                            FROM MY_LIBRARY 
                            WHERE ({title_filter})
                              AND (LOWER(BOOK_TITLE) LIKE {pq} 
                               OR LOWER(BOOK_CONTENT) LIKE {pq})
                            ORDER BY 
                                CASE WHEN LOWER(BOOK_TITLE) LIKE {pq} THEN 0 ELSE 1 END,
                                BOOK_TITLE DESC
                        ) WHERE ROWNUM <= {pl}
                    """
                else:
                    sql = f"""
                        SELECT BOOK_TITLE, BOOK_CONTENT
                        FROM MY_LIBRARY 
                        WHERE ({title_filter})
                          AND (LOWER(BOOK_TITLE) LIKE {pq} 
                               OR LOWER(BOOK_CONTENT) LIKE {pq})
                        ORDER BY 
                            CASE WHEN LOWER(BOOK_TITLE) LIKE {pq} THEN 0 ELSE 1 END,
                            BOOK_TITLE DESC
                        LIMIT {pl}
                    """
                cursor.execute(sql, (sql_filter, limit))
            
            results = []
            for row in cursor.fetchall():
                title = row[0]
                content = self._read_clob(row[1])
                
                if not content:
                    results.append({'title': title, 'content': ""})
                    continue

                # Find the best snippet and identify the page
                content_lower = content.lower()
                match_idx = -1
                
                # Look for the first keyword match in the content
                for kw in keywords:
                    match_idx = content_lower.find(kw)
                    if match_idx != -1:
                        break
                
                if match_idx == -1:
                    snippet = content[:2500]
                else:
                    marker_pos = content_lower.rfind("--- page", 0, match_idx)
                    page_header = ""
                    if marker_pos != -1:
                        line_end = content.find("\n", marker_pos)
                        if line_end != -1:
                            page_header = content[marker_pos:line_end].strip()
                    best_start = max(0, match_idx - 500)
                    snippet = content[best_start : best_start + 2500]
                    if page_header and page_header not in snippet:
                        snippet = f"{page_header}\n... [CONVERSATION CONTEXT] ...\n{snippet}"
                    elif not page_header:
                        first_marker = content_lower.find("--- page")
                        if first_marker != -1 and first_marker > match_idx:
                             snippet = "--- Page 1 (Likely) ---\n" + snippet
                
                results.append({'title': title, 'content': snippet})
            
            return results
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
        finally:
            conn.close()

    # --- CONVERSATION MANAGEMENT ---

    def save_conversation(self, user_id, assistant_type, user_message, ai_response):
        """Save a chat turn"""
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            pu = self._get_placeholder(1, "u")
            pa = self._get_placeholder(2, "a")
            pm = self._get_placeholder(3, "m")
            pr = self._get_placeholder(4, "r")
            
            if self.db_type == 'oracle':
                cursor.execute(
                    f"INSERT INTO CONVERSATIONS (ID, USER_ID, ASSISTANT_TYPE, USER_MESSAGE, AI_RESPONSE) VALUES (CONVERSATION_SEQ.NEXTVAL, {pu}, {pa}, {pm}, {pr})",
                    u=user_id, a=assistant_type, m=user_message, r=ai_response
                )
            else:
                cursor.execute(
                    f"INSERT INTO CONVERSATIONS (USER_ID, ASSISTANT_TYPE, USER_MESSAGE, AI_RESPONSE) VALUES ({pu}, {pa}, {pm}, {pr})",
                    (user_id, assistant_type, user_message, ai_response)
                )
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to save conversation: {e}")
        finally:
            if conn: conn.close()

    def get_conversations(self, user_id, assistant_type='all', limit=20):
        """Fetch recent history for a user"""
        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            
            pu = self._get_placeholder(1, "u")
            pl = self._get_placeholder(2, "l")
            params = [user_id, limit]
            
            sql_base = f"SELECT USER_MESSAGE, AI_RESPONSE, TO_CHAR(CREATED_AT, 'YYYY-MM-DD HH24:MI') FROM CONVERSATIONS WHERE USER_ID = {pu}"
            
            if assistant_type != 'all' and assistant_type is not None:
                pa = self._get_placeholder(len(params)+1, "a")
                sql_base += f" AND ASSISTANT_TYPE = {pa}"
                params.insert(1, assistant_type) # u, a, l
            
            sql_base += " ORDER BY CREATED_AT DESC"
            
            if self.db_type == 'oracle':
                sql = f"SELECT * FROM ({sql_base}) WHERE ROWNUM <= {pl}"
            else:
                sql = f"{sql_base} LIMIT {pl}"
            
            cursor.execute(sql, tuple(params))
            results = []
            for row in cursor.fetchall():
                results.append({
                    'user_message': self._read_clob(row[0]),
                    'ai_response': self._read_clob(row[1]),
                    'created_at': row[2]
                })
            return results
        except Exception as e:
            logger.error(f"Error fetching conversations: {e}")
            return []
        finally:
            if conn: conn.close()

    def get_user_stats(self, user_id):
        """Get user statistics for dashboard"""
        conn = self.get_connection()
        stats = {'conversations': 0, 'study_hours': 0, 'topics_mastered': 0, 'exams_completed': 0}
        try:
            cursor = conn.cursor()
            p1 = self._get_placeholder(1, "1")
            p2 = self._get_placeholder(2, "2")
            
            # 1. Total Conversations
            cursor.execute(f"SELECT COUNT(*) FROM CONVERSATIONS WHERE USER_ID = {p1}", (user_id,))
            res = cursor.fetchone()
            if res: stats['conversations'] = res[0]
            
            # 2. Estimated Study Hours
            stats['study_hours'] = round(float(stats['conversations']) * 0.25, 1)
            
            # 3. Topics Mastered
            cursor.execute(f"SELECT COUNT(DISTINCT ASSISTANT_TYPE) FROM CONVERSATIONS WHERE USER_ID = {p1}", (user_id,))
            res = cursor.fetchone()
            if res: stats['topics_mastered'] = res[0]
            
            # 4. Exams Completed
            cursor.execute(f"SELECT COUNT(*) FROM CONVERSATIONS WHERE ASSISTANT_TYPE = 'exam' AND USER_ID = {p1}", (user_id,))
            res = cursor.fetchone()
            if res: stats['exams_completed'] = res[0]
            
            return stats
        except Exception as e:
            logger.error(f"Error fetching user stats: {e}")
            return stats
        finally:
            conn.close()
