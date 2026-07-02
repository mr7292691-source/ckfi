"""
Tech Stack Deep Analysis Service
Computes LOC per language (%), cyclomatic complexity, integrations, entry points
"""

import re
import os
from typing import List, Dict, Any, Tuple
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)

# ── Language colour palette ────────────────────────────────────────────────────

LANGUAGE_COLORS: Dict[str, str] = {
    "python": "#3776ab",
    "javascript": "#f7df1e",
    "typescript": "#3178c6",
    "csharp": "#239120",
    "java": "#b07219",
    "sql": "#e38c00",
    "tsql": "#e38c00",
    "plsql": "#c44a00",
    "html": "#e34c26",
    "css": "#563d7c",
    "go": "#00add8",
    "rust": "#dea584",
    "php": "#4f5d95",
    "ruby": "#701516",
    "c": "#555555",
    "cpp": "#f34b7d",
    "kotlin": "#a97bff",
    "swift": "#f05138",
    "scala": "#dc322f",
    "cobol": "#8a6db0",
    "vb": "#945db7",
    "xml": "#0060ac",
    "json": "#8bc34a",
    "yaml": "#cb171e",
    "markdown": "#083fa1",
    "powershell": "#012456",
    "shell": "#89e051",
    "abap": "#e8274b",
    "rpg": "#4d8bc9",
    "rpgle": "#4d8bc9",
    # .NET UI / Microsoft
    "xaml": "#0c54cc",
    "razor": "#512bd4",
    "aspnet": "#512bd4",
    "msbuild": "#94a3b8",
    "fsharp": "#378bba",
    # JVM extras
    "clojure": "#5881d8",
    "groovy": "#4298b8",
    "kotlin": "#a97bff",
    # Mobile / Frontend
    "dart": "#0175c2",
    "svelte": "#ff3e00",
    "vue": "#42b883",
    "elm": "#60b5cc",
    "handlebars": "#f7931e",
    "pug": "#a86454",
    "jinja": "#b41717",
    "liquid": "#7ab55c",
    # Systems / Functional
    "haskell": "#5e5086",
    "elixir": "#6e4a7e",
    "erlang": "#b83998",
    "ocaml": "#ef7a08",
    "rust": "#dea584",
    "go": "#00add8",
    "swift": "#f05138",
    "objc": "#438eff",
    "ruby": "#701516",
    "perl": "#0298c3",
    "php": "#4f5d95",
    # Data science
    "r": "#198ce7",
    "julia": "#9558b2",
    "sas": "#1e4f8c",
    "jupyter": "#f37626",
    # Low-level / Hardware
    "assembly": "#6e4c13",
    "vhdl": "#adb2cb",
    "verilog": "#b2b7f8",
    "systemverilog": "#8080ff",
    "c": "#555555",
    "cpp": "#f34b7d",
    # Legacy enterprise
    "vbnet": "#945db7",
    "wsdl": "#0060ac",
    "xsd": "#0060ac",
    "xslt": "#0060ac",
    "pascal": "#e3a04a",
    "powerbuilder": "#003399",
    "pli": "#4d4d4d",
    "cl": "#003366",
    "jcl": "#003366",
    # Analytics / Query
    "pig": "#c55a11",
    # DevOps / Config
    "terraform": "#7b42bc",
    "dockerfile": "#0db7ed",
    "puppet": "#ffae1a",
    "nix": "#7ebae4",
    "bazel": "#76d275",
    "makefile": "#427819",
    "batch": "#c0c0c0",
    "bicep": "#003087",
    # Generic
    "config": "#6b7280",
    "text": "#6b7280",
    "binary": "#374151",
    "document": "#f97316",
    "xml": "#0060ac",
    "ini": "#6b7280",
    "toml": "#9c4221",
}

# ── Integration detection patterns ─────────────────────────────────────────────

INTEGRATION_PATTERNS: Dict[str, Dict] = {
    "SQL Server / MSSQL": {
        "patterns": [
            r"SqlConnection", r"SqlCommand", r"SqlDataAdapter",
            r"Data Source=.*Initial Catalog=", r"System\.Data\.SqlClient",
            r"Microsoft\.Data\.SqlClient", r"MSSQL",
        ],
        "type": "database", "color": "#e38c00",
    },
    "Oracle DB": {
        "patterns": [
            r"OracleConnection", r"OracleCommand", r"cx_Oracle",
            r"oracle\.jdbc", r"ORACLE_HOME", r"\bNVL\s*\(", r"\bTO_DATE\s*\(",
        ],
        "type": "database", "color": "#f80000",
    },
    "PostgreSQL": {
        "patterns": [
            r"psycopg2", r"Npgsql", r"PgConnection",
            r"postgres://", r"pg\.connect", r"pg_connect",
        ],
        "type": "database", "color": "#336791",
    },
    "MySQL / MariaDB": {
        "patterns": [
            r"MySqlConnection", r"mysql\.connect", r"mysql2",
            r"MySQL Connector", r"mariadb",
        ],
        "type": "database", "color": "#4479a1",
    },
    "HTTP / REST Clients": {
        "patterns": [
            r"HttpClient\b", r"requests\.get\b", r"requests\.post\b",
            r"axios\.", r"\bfetch\s*\(", r"RestTemplate",
            r"WebClient\b", r"HttpWebRequest", r"urllib\.request",
            r"OkHttpClient", r"Retrofit",
        ],
        "type": "external_api", "color": "#22d3ee",
    },
    "SOAP / Web Services": {
        "patterns": [
            r"<wsdl:", r"SoapClient", r"ServiceReference",
            r"WebServiceClient", r"\.wsdl\b", r"System\.Web\.Services",
            r"Add Service Reference",
        ],
        "type": "external_api", "color": "#94a3b8",
    },
    "Azure Service Bus": {
        "patterns": [
            r"ServiceBusClient", r"azure\.servicebus",
            r"Microsoft\.Azure\.ServiceBus", r"ServiceBusSender",
        ],
        "type": "messaging", "color": "#0078d4",
    },
    "Kafka": {
        "patterns": [
            r"KafkaConsumer", r"KafkaProducer",
            r"kafka-python", r"confluent_kafka", r"kafka\.bootstrap",
        ],
        "type": "messaging", "color": "#231f20",
    },
    "RabbitMQ": {
        "patterns": [
            r"pika\.connect", r"RabbitMQ",
            r"IModel.*BasicPublish", r"ConnectionFactory.*rabbitmq",
        ],
        "type": "messaging", "color": "#ff6600",
    },
    "Azure Blob Storage": {
        "patterns": [
            r"BlobClient\b", r"BlobServiceClient",
            r"azure\.storage\.blob", r"CloudBlobContainer",
        ],
        "type": "cloud_storage", "color": "#0078d4",
    },
    "AWS S3": {
        "patterns": [
            r"boto3\.client.*s3", r"S3Client\b",
            r"AmazonS3", r"GetObjectCommand",
        ],
        "type": "cloud_storage", "color": "#ff9900",
    },
    "SFTP / FTP": {
        "patterns": [
            r"SftpClient", r"FtpClient",
            r"paramiko\.SSHClient", r"ftplib\.FTP",
        ],
        "type": "file_transfer", "color": "#64748b",
    },
    "Email (SMTP)": {
        "patterns": [
            r"SmtpClient\b", r"smtplib\.SMTP",
            r"SendGrid", r"MailMessage\b", r"nodemailer",
        ],
        "type": "notification", "color": "#ea4335",
    },
    "LDAP / Active Directory": {
        "patterns": [
            r"DirectoryEntry\b", r"LdapConnection",
            r"System\.DirectoryServices", r"ldap3\b", r"ActiveDirectory",
        ],
        "type": "authentication", "color": "#0078d4",
    },
    "File System I/O": {
        "patterns": [
            r"File\.Open\b", r"File\.ReadAll",
            r"fs\.readFile\b", r"open\s*\([^)]*['\"]r",
            r"\bfopen\s*\(", r"StreamReader\b", r"FileStream\b",
        ],
        "type": "file_system", "color": "#84cc16",
    },
}

# ── Decision-point keywords for cyclomatic complexity ──────────────────────────

DECISION_KEYWORDS: Dict[str, List[str]] = {
    "python":     [r"\bif\b", r"\belif\b", r"\bfor\b", r"\bwhile\b", r"\bexcept\b", r"\band\b", r"\bor\b"],
    "javascript": [r"\bif\b", r"\belse\s+if\b", r"\bfor\b", r"\bwhile\b", r"\bcatch\b", r"&&", r"\|\|", r"\?\s*\w"],
    "typescript": [r"\bif\b", r"\belse\s+if\b", r"\bfor\b", r"\bwhile\b", r"\bcatch\b", r"&&", r"\|\|", r"\?\s*\w"],
    "csharp":     [r"\bif\b", r"\belse\s+if\b", r"\bfor\b", r"\bforeach\b", r"\bwhile\b", r"\bcatch\b", r"\bcase\b", r"&&", r"\|\|"],
    "java":       [r"\bif\b", r"\belse\s+if\b", r"\bfor\b", r"\bwhile\b", r"\bcatch\b", r"\bcase\b", r"&&", r"\|\|"],
    "sql":        [r"\bIF\b", r"\bCASE\b", r"\bWHEN\b", r"\bAND\b", r"\bOR\b", r"\bEXISTS\b", r"\bNOT\s+EXISTS\b"],
    "tsql":       [r"\bIF\b", r"\bCASE\b", r"\bWHEN\b", r"\bAND\b", r"\bOR\b", r"\bEXISTS\b"],
    "plsql":      [r"\bIF\b", r"\bELSIF\b", r"\bCASE\b", r"\bWHEN\b", r"\bFOR\b", r"\bWHILE\b", r"\bEXCEPTION\b"],
    "php":        [r"\bif\b", r"\belseif\b", r"\bfor\b", r"\bforeach\b", r"\bwhile\b", r"\bcatch\b", r"\bcase\b", r"&&", r"\|\|"],
    "ruby":       [r"\bif\b", r"\belsif\b", r"\bunless\b", r"\bfor\b", r"\bwhile\b", r"\brescue\b", r"\bcase\b", r"&&", r"\|\|"],
    "go":         [r"\bif\b", r"\belse\s+if\b", r"\bfor\b", r"\bselect\b", r"\bcase\b", r"&&", r"\|\|"],
    "cobol":      [r"\bIF\b", r"\bELSE\b", r"\bEVALUATE\b", r"\bWHEN\b", r"\bPERFORM\b"],
    "rpg":        [r"\bIF\b", r"\bELSEIF\b", r"\bSELECT\b", r"\bWHEN\b", r"\bDO\b", r"\bDOW\b", r"\bDOU\b"],
    "default":    [r"\bif\b", r"\bfor\b", r"\bwhile\b", r"\bcase\b", r"&&", r"\|\|"],
}

# ── Entry point patterns ────────────────────────────────────────────────────────

ENTRY_PATTERNS = [
    (r"static\s+void\s+Main\s*\(", "Application Entry", ["csharp", "vb"]),
    (r"def\s+main\s*\(\s*\)|if\s+__name__\s*==\s*['\"]__main__['\"]", "Application Entry", ["python"]),
    (r"public\s+static\s+void\s+main\s*\(", "Application Entry", ["java", "kotlin", "scala"]),
    (r"\[Route\s*\(|\[HttpGet\]|\[HttpPost\]|\[HttpPut\]|\[HttpDelete\]", "API Endpoint", ["csharp"]),
    (r"@RequestMapping|@GetMapping|@PostMapping|@PutMapping|@DeleteMapping", "API Endpoint", ["java", "kotlin"]),
    (r"@app\.route|@router\.\w+|@app\.(get|post|put|delete)\s*\(", "API Endpoint", ["python"]),
    (r"app\.(get|post|put|delete)\s*\(|router\.(get|post|put|delete)\s*\(", "API Endpoint", ["javascript", "typescript"]),
    (r"\[ApiController\]|@RestController", "MVC Controller", ["csharp", "java"]),
    (r"@Scheduled\s*\(|@Cron\s*\(|schedule\.every\(|TimerTrigger", "Scheduled Job", []),
    (r"class\s+\w*(Consumer|Processor|Worker|Listener)\b", "Message Consumer", []),
    (r"addEventListener\s*\(|\.on\s*\(['\"]|window\.onload", "Event Handler", ["javascript", "typescript"]),
]


class TechStackService:
    """Deep tech stack analysis: LOC, complexity, integrations, entry points."""

    # ── Public API ──────────────────────────────────────────────────────────────

    def analyze(self, chunks: List[Any]) -> Dict[str, Any]:
        languages = self._compute_loc_per_language(chunks)
        total_lines = sum(l["lines"] for l in languages)

        for lang in languages:
            lang["percentage"] = round(lang["lines"] / max(total_lines, 1) * 100, 1)
            key = lang["name"].lower().replace(" ", "").replace("#", "sharp").replace("/", "").replace("+", "")
            lang["color"] = LANGUAGE_COLORS.get(key, "#94a3b8")

        languages.sort(key=lambda x: x["lines"], reverse=True)

        return {
            "languages": languages,
            "total_lines": total_lines,
            "total_files": sum(l["files"] for l in languages),
            "complexity": self._compute_complexity(chunks),
            "integrations": self._detect_integrations(chunks),
            "entry_points": self._detect_entry_points(chunks),
        }

    # ── LOC per language ────────────────────────────────────────────────────────

    def _compute_loc_per_language(self, chunks: List[Any]) -> List[Dict]:
        """
        Reconstruct per-file LOC from chunks, then aggregate by language.
        For chunked files (chunk_size ≈ 1000 chars, overlap ≈ 200):
          net new chars per extra chunk ≈ 800
          extra_lines ≈ n_extra * 800 / avg_chars_per_line
        """
        file_data: Dict[str, Dict] = {}

        for chunk in chunks:
            fp   = getattr(chunk, "file_path",   "") or ""
            lang = getattr(chunk, "language",     "unknown") or "unknown"
            content = getattr(chunk, "content",   "") or ""
            idx  = getattr(chunk, "chunk_index",  0) or 0

            if fp not in file_data:
                file_data[fp] = {"language": lang, "chunk0": None, "max_idx": 0}
            if idx == 0:
                file_data[fp]["chunk0"] = content
            file_data[fp]["max_idx"] = max(file_data[fp]["max_idx"], idx)

        lang_stats: Dict[str, Dict] = {}

        for fp, d in file_data.items():
            lang = d["language"]
            n_chunks = d["max_idx"] + 1
            first = d["chunk0"] or ""

            if first:
                first_lines = first.count("\n") + 1
                avg_cpl = len(first) / max(first_lines, 1)
                extra_lines = int((n_chunks - 1) * 800 / max(avg_cpl, 15))
                loc = first_lines + extra_lines
            else:
                loc = n_chunks * 25  # rough fallback

            if lang not in lang_stats:
                lang_stats[lang] = {"files": set(), "lines": 0}
            lang_stats[lang]["files"].add(fp)
            lang_stats[lang]["lines"] += loc

        return [
            {"name": lang, "files": len(d["files"]), "lines": d["lines"]}
            for lang, d in lang_stats.items()
            if d["lines"] > 0
        ]

    # ── Cyclomatic complexity ───────────────────────────────────────────────────

    def _compute_complexity(self, chunks: List[Any]) -> Dict[str, Any]:
        """
        CC proxy per file: 1 + Σ decision_point_matches across all chunks.
        Overlap deflation: divide accumulated count by (1 + chunks * 0.15).
        """
        file_cc: Dict[str, Dict] = {}

        for chunk in chunks:
            fp   = getattr(chunk, "file_path",  "") or ""
            lang = getattr(chunk, "language",   "unknown") or "unknown"
            content = getattr(chunk, "content", "") or ""

            if fp not in file_cc:
                file_cc[fp] = {"score": 1, "language": lang, "n_chunks": 0}

            patterns = DECISION_KEYWORDS.get(lang.lower(), DECISION_KEYWORDS["default"])
            dp = sum(len(re.findall(p, content, re.IGNORECASE)) for p in patterns)
            file_cc[fp]["score"] += dp
            file_cc[fp]["n_chunks"] += 1

        if not file_cc:
            return {"average": 0, "distribution": {"low": 0, "medium": 0, "high": 0, "critical": 0}, "hotspots": []}

        # Normalise multi-chunk inflation
        for d in file_cc.values():
            if d["n_chunks"] > 1:
                d["score"] = max(1, int(d["score"] / (1 + d["n_chunks"] * 0.15)))

        scores = [d["score"] for d in file_cc.values()]
        avg_cc = round(sum(scores) / len(scores), 1)

        dist = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for s in scores:
            if s <= 10:
                dist["low"] += 1
            elif s <= 20:
                dist["medium"] += 1
            elif s <= 50:
                dist["high"] += 1
            else:
                dist["critical"] += 1

        hotspots = sorted(
            [{"file": os.path.basename(fp), "full_path": fp,
              "score": d["score"], "language": d["language"]}
             for fp, d in file_cc.items()],
            key=lambda x: x["score"], reverse=True,
        )[:15]

        return {
            "average": avg_cc,
            "distribution": dist,
            "total_files": len(file_cc),
            "hotspots": hotspots,
        }

    # ── Integration detection ───────────────────────────────────────────────────

    def _detect_integrations(self, chunks: List[Any]) -> List[Dict[str, Any]]:
        file_content: Dict[str, str] = {}
        for chunk in chunks:
            fp = getattr(chunk, "file_path", "") or ""
            content = getattr(chunk, "content", "") or ""
            file_content[fp] = file_content.get(fp, "") + " " + content

        detected: Dict[str, Dict] = {}

        for name, cfg in INTEGRATION_PATTERNS.items():
            matching_files: set = set()
            occurrences = 0

            for fp, content in file_content.items():
                hits = sum(len(re.findall(p, content, re.IGNORECASE)) for p in cfg["patterns"])
                if hits:
                    matching_files.add(os.path.basename(fp))
                    occurrences += hits

            if matching_files:
                detected[name] = {
                    "name": name,
                    "type": cfg["type"],
                    "color": cfg["color"],
                    "files": len(matching_files),
                    "occurrences": occurrences,
                    "file_names": sorted(matching_files)[:5],
                }

        return sorted(detected.values(), key=lambda x: x["occurrences"], reverse=True)

    # ── Entry points ────────────────────────────────────────────────────────────

    def _detect_entry_points(self, chunks: List[Any]) -> List[Dict[str, Any]]:
        file_data: Dict[str, Tuple[str, str]] = {}
        for chunk in chunks:
            fp   = getattr(chunk, "file_path",  "") or ""
            lang = getattr(chunk, "language",   "") or ""
            content = getattr(chunk, "content", "") or ""
            old_c, _ = file_data.get(fp, ("", lang))
            file_data[fp] = (old_c + " " + content, lang)

        results: Dict[str, Dict] = {}
        for fp, (content, lang) in file_data.items():
            for pattern, ep_type, target_langs in ENTRY_PATTERNS:
                if target_langs and lang.lower() not in target_langs:
                    continue
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    key = f"{fp}:{ep_type}"
                    if key not in results:
                        results[key] = {
                            "file": os.path.basename(fp),
                            "full_path": fp,
                            "type": ep_type,
                            "count": 0,
                            "language": lang,
                        }
                    results[key]["count"] += len(matches)

        return sorted(results.values(), key=lambda x: x["count"], reverse=True)[:20]
