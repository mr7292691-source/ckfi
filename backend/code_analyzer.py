"""
Enhanced Code Analyzer with GitHub Integration
Supports 20+ programming languages with detailed metadata extraction
"""

import os
import re
import zipfile
import tempfile
import shutil
from typing import List, Dict, Any, Optional
import logging
from pathlib import Path
import subprocess

logger = logging.getLogger(__name__)


class GitHubIntegration:
    """Handle GitHub repository cloning and access"""
    
    @staticmethod
    def is_git_available() -> bool:
        """Check if git is installed"""
        try:
            subprocess.run(
                ["git", "--version"],
                capture_output=True,
                check=True
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
    
    @staticmethod
    def clone_repository(
        repo_url: str,
        branch: str = "main",
        access_token: Optional[str] = None,
        target_dir: Optional[str] = None
    ) -> str:
        """
        Clone a GitHub repository
        
        Args:
            repo_url: Repository URL
            branch: Branch name (default: main)
            access_token: Optional access token for private repos
            target_dir: Optional target directory
            
        Returns:
            Path to cloned repository
        """
        if not GitHubIntegration.is_git_available():
            raise RuntimeError("Git is not installed. Please install git to use GitHub integration.")
        
        # Create temporary directory if not provided
        if target_dir is None:
            target_dir = tempfile.mkdtemp(prefix="ckfe_repo_")
        
        # Add access token to URL if provided
        if access_token and "github.com" in repo_url:
            # Convert https://github.com/user/repo to https://token@github.com/user/repo
            repo_url = repo_url.replace("https://", f"https://{access_token}@")
        
        try:
            # Clone repository
            logger.info(f"Cloning repository: {repo_url} (branch: {branch})")
            subprocess.run(
                ["git", "clone", "-b", branch, "--depth", "1", repo_url, target_dir],
                capture_output=True,
                check=True,
                text=True
            )
            logger.info(f"Repository cloned successfully to: {target_dir}")
            return target_dir
            
        except subprocess.CalledProcessError as e:
            logger.error(f"Git clone failed: {e.stderr}")
            raise RuntimeError(f"Failed to clone repository: {e.stderr}")


class CodeAnalyzer:
    """Analyze code files and extract metadata"""
    
    # Supported file extensions
    SUPPORTED_EXTENSIONS = {
        # ── Python ────────────────────────────────────────────────────────────
        '.py': 'python',
        '.pyw': 'python',
        '.pyi': 'python',        # type stubs
        '.ipynb': 'jupyter',     # Jupyter notebooks

        # ── .NET / C# ─────────────────────────────────────────────────────────
        '.cs': 'csharp',
        '.vb': 'vbnet',
        '.aspx': 'aspnet',
        '.ascx': 'aspnet',
        '.cshtml': 'razor',
        '.razor': 'razor',
        '.csproj': 'msbuild',
        '.vbproj': 'msbuild',
        '.fsproj': 'msbuild',
        '.sln': 'msbuild',
        '.resx': 'xml',
        '.config': 'xml',
        '.edmx': 'xml',
        '.xaml': 'xaml',        # WPF / MAUI / Silverlight UI markup
        '.axaml': 'xaml',
        '.manifest': 'xml',     # Windows app manifests
        '.appxmanifest': 'xml',
        '.wapproj': 'msbuild',   # Windows Application Packaging project
        '.settings': 'xml',      # Visual Studio settings file
        '.ico': 'binary',        # Icon files
        '.png': 'binary',
        '.jpg': 'binary',
        '.jpeg': 'binary',
        '.gif': 'binary',
        '.svg': 'xml',
        '.ttf': 'binary',
        '.woff': 'binary',
        '.woff2': 'binary',

        # ── Java / JVM ────────────────────────────────────────────────────────
        '.java': 'java',
        '.kt': 'kotlin',
        '.kts': 'kotlin',        # Kotlin script
        '.scala': 'scala',
        '.groovy': 'groovy',
        '.gradle': 'groovy',
        '.jsp': 'java',
        '.jspx': 'java',
        '.clj': 'clojure',       # Clojure
        '.cljs': 'clojure',
        '.cljc': 'clojure',

        # ── JavaScript / TypeScript / Frontend ───────────────────────────────
        '.js': 'javascript',
        '.jsx': 'javascript',
        '.ts': 'typescript',
        '.tsx': 'typescript',
        '.vue': 'vue',
        '.svelte': 'svelte',
        '.mjs': 'javascript',
        '.cjs': 'javascript',
        '.dart': 'dart',         # Flutter / Dart
        # Template engines
        '.hbs': 'handlebars',
        '.handlebars': 'handlebars',
        '.ejs': 'html',
        '.pug': 'pug',
        '.jade': 'pug',
        '.njk': 'html',
        '.jinja': 'jinja',
        '.j2': 'jinja',
        '.liquid': 'liquid',

        # ── Web / Styles ──────────────────────────────────────────────────────
        '.html': 'html',
        '.htm': 'html',
        '.css': 'css',
        '.scss': 'scss',
        '.sass': 'sass',
        '.less': 'less',

        # ── Database / SQL ────────────────────────────────────────────────────
        '.sql': 'sql',
        '.ddl': 'sql',
        '.dml': 'sql',
        '.prc': 'sql',       # stored procedures
        '.fnc': 'sql',       # functions
        '.trg': 'sql',       # triggers
        '.vw': 'sql',        # views
        '.pkb': 'plsql',     # Oracle PL/SQL package body
        '.pks': 'plsql',     # Oracle PL/SQL package spec
        '.pls': 'plsql',
        '.sqb': 'sql',       # SQL Anywhere
        '.hql': 'sql',       # Hive Query Language
        '.pig': 'pig',       # Apache Pig

        # ── Systems / Low-level ───────────────────────────────────────────────
        '.go': 'go',
        '.mod': 'go',            # Go modules
        '.rs': 'rust',
        '.c': 'c',
        '.h': 'c',
        '.cpp': 'cpp',
        '.hpp': 'cpp',
        '.cc': 'cpp',
        '.hh': 'cpp',
        '.cxx': 'cpp',
        '.swift': 'swift',
        '.m': 'objc',            # Objective-C
        '.mm': 'objc',
        '.rb': 'ruby',
        '.erb': 'ruby',          # Rails templates
        '.rake': 'ruby',         # Rake tasks
        '.gemspec': 'ruby',
        '.php': 'php',
        '.phtml': 'php',         # PHP templates
        '.perl': 'perl',
        '.pl': 'perl',
        '.pm': 'perl',
        # Functional languages
        '.fs': 'fsharp',         # F#
        '.fsi': 'fsharp',
        '.fsx': 'fsharp',
        '.hs': 'haskell',        # Haskell
        '.lhs': 'haskell',
        '.elm': 'elm',           # Elm
        '.ex': 'elixir',         # Elixir
        '.exs': 'elixir',
        '.erl': 'erlang',        # Erlang
        '.hrl': 'erlang',
        '.ml': 'ocaml',          # OCaml
        '.mli': 'ocaml',
        # Data science / analytics
        '.r': 'r',               # R
        '.rmd': 'r',
        '.sas': 'sas',           # SAS
        '.jl': 'julia',          # Julia
        # Low-level / Hardware
        '.asm': 'assembly',
        '.s': 'assembly',
        '.nasm': 'assembly',
        '.vhd': 'vhdl',          # VHDL (hardware description)
        '.vhdl': 'vhdl',
        '.v': 'verilog',         # Verilog
        '.sv': 'systemverilog',  # SystemVerilog
        # Mobile
        '.xib': 'xml',           # iOS Interface Builder
        '.storyboard': 'xml',    # iOS Storyboard
        '.pbxproj': 'config',    # Xcode project

        # ── SAP ABAP ─────────────────────────────────────────────────────────
        '.abap': 'abap',
        '.prog': 'abap',

        # ── IBM RPG (AS/400) ─────────────────────────────────────────────────
        '.rpg': 'rpg',
        '.rpgle': 'rpg',
        '.sqlrpgle': 'rpg',
        '.rpgiv': 'rpg',
        '.clle': 'cl',       # Control Language
        '.clp': 'cl',

        # ── IBM JCL ───────────────────────────────────────────────────────────
        '.jcl': 'jcl',
        '.proc': 'jcl',

        # ── PL/I ──────────────────────────────────────────────────────────────
        '.pli': 'pli',
        '.pl1': 'pli',
        '.pl/i': 'pli',

        # ── PowerBuilder ──────────────────────────────────────────────────────
        '.pbl': 'powerbuilder',
        '.pbd': 'powerbuilder',
        '.sru': 'powerbuilder',
        '.srw': 'powerbuilder',
        '.srj': 'powerbuilder',

        # ── Delphi / Pascal ───────────────────────────────────────────────────
        '.pas': 'pascal',
        '.dpr': 'pascal',
        '.dfm': 'pascal',

        # ── VBA / VBScript ────────────────────────────────────────────────────
        '.bas': 'vba',
        '.cls': 'vba',
        '.frm': 'vba',
        '.vbs': 'vbscript',

        # ── Shell / Scripts ───────────────────────────────────────────────────
        '.sh': 'shell',
        '.bash': 'shell',
        '.zsh': 'shell',
        '.fish': 'shell',
        '.ps1': 'powershell',
        '.psm1': 'powershell',
        '.bat': 'batch',
        '.cmd': 'batch',

        # ── Web Services / Schema ─────────────────────────────────────────────
        '.wsdl': 'wsdl',
        '.xsd': 'xsd',
        '.xsl': 'xslt',
        '.xslt': 'xslt',
        '.wadl': 'wadl',
        '.raml': 'yaml',

        # ── Config / Data ─────────────────────────────────────────────────────
        '.json': 'json',
        '.yaml': 'yaml',
        '.yml': 'yaml',
        '.xml': 'xml',
        '.toml': 'toml',
        '.ini': 'ini',
        '.conf': 'config',
        '.env': 'config',
        '.properties': 'config',

        # ── Build / DevOps ────────────────────────────────────────────────────
        '.dockerfile': 'dockerfile',
        '.makefile': 'makefile',
        '.mk': 'makefile',
        '.pom': 'xml',
        '.tf': 'terraform',
        '.tfvars': 'terraform',
        '.hcl': 'terraform',     # HashiCorp Config Language (Terraform/Vault/Consul)
        '.bicep': 'bicep',
        '.pp': 'puppet',         # Puppet
        '.nix': 'nix',           # Nix
        '.bazel': 'bazel',       # Bazel build
        '.bzl': 'bazel',

        # ── Documentation ────────────────────────────────────────────────────
        '.md': 'markdown',
        '.rst': 'restructuredtext',
        '.adoc': 'asciidoc',
        '.txt': 'text',
        '.log': 'text',
        '.pdf': 'document',
        '.docx': 'document',
        '.doc': 'document',
        '.rtf': 'document',
        '.hocr': 'xml',         # HTML OCR format
        '.transcript': 'text',

        # ── Editor / VCS config ───────────────────────────────────────────────
        '.editorconfig': 'config',
        '.gitignore': 'config',
        '.gitattributes': 'config',
        '.gitmodules': 'config',
        '.npmrc': 'config',
        '.eslintrc': 'config',
        '.prettierrc': 'config',
        '.babelrc': 'config',
        '.nvmrc': 'config',
        '.dockerignore': 'config',

        # ── Infrastructure / DevOps ───────────────────────────────────────────
        '.github': 'config',
        '.circleci': 'config',
        '.helmignore': 'config',
    }
    
    # Directories to ignore
    IGNORE_DIRS = {
        'node_modules', 'venv', 'env', '.git', '.svn', '__pycache__',
        'dist', 'build', 'target', 'bin', 'obj', '.next', '.nuxt',
        'coverage', '.pytest_cache', '.mypy_cache', '.tox',
        'vendor', 'packages', '.idea', '.vscode'
    }
    
    # Max file size (2MB)
    MAX_FILE_SIZE = 2 * 1024 * 1024
    
    def __init__(self):
        self.file_count = 0
        self.total_lines = 0
        self.total_size = 0
        self.language_stats = {}
    
    def analyze_directory(self, directory: str) -> List[Dict[str, Any]]:
        """
        Analyze all code files in a directory
        
        Args:
            directory: Path to directory
            
        Returns:
            List of document metadata dictionaries
        """
        documents = []
        
        for root, dirs, files in os.walk(directory):
            # Remove ignored directories
            dirs[:] = [d for d in dirs if d not in self.IGNORE_DIRS]
            
            for file in files:
                file_path = os.path.join(root, file)
                ext = os.path.splitext(file)[1].lower()
                
                # Check if supported extension
                if ext in self.SUPPORTED_EXTENSIONS:
                    try:
                        file_size = os.path.getsize(file_path)
                        
                        # Skip files that are too large
                        if file_size > self.MAX_FILE_SIZE:
                            logger.warning(f"Skipping large file: {file_path} ({file_size} bytes)")
                            continue
                        
                        # Read and analyze file
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            content = f.read()
                        
                        # Extract metadata
                        metadata = self._extract_metadata(content, file_path, ext)
                        
                        # Chunk content
                        chunks = self._chunk_content(content, file_path, metadata)
                        documents.extend(chunks)
                        
                        # Update statistics
                        self.file_count += 1
                        self.total_lines += metadata['lines_of_code']
                        self.total_size += file_size
                        
                        language = self.SUPPORTED_EXTENSIONS[ext]
                        self.language_stats[language] = self.language_stats.get(language, 0) + 1
                        
                    except Exception as e:
                        logger.error(f"Error analyzing file {file_path}: {str(e)}")
        
        logger.info(f"Analyzed {self.file_count} files, {self.total_lines} lines of code")
        return documents
    
    def analyze_github_repo(
        self,
        repo_url: str,
        branch: str = "main",
        access_token: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Clone and analyze a GitHub repository
        
        Args:
            repo_url: Repository URL
            branch: Branch name
            access_token: Optional access token
            
        Returns:
            List of document metadata dictionaries
        """
        temp_dir = None
        try:
            # Clone repository
            temp_dir = GitHubIntegration.clone_repository(repo_url, branch, access_token)
            
            # Analyze cloned repository
            documents = self.analyze_directory(temp_dir)
            
            return documents
            
        finally:
            # Cleanup temporary directory
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
                logger.info(f"Cleaned up temporary directory: {temp_dir}")
    
    def analyze_zip_file(self, zip_path: str) -> List[Dict[str, Any]]:
        """
        Extract and analyze a ZIP file
        
        Args:
            zip_path: Path to ZIP file
            
        Returns:
            List of document metadata dictionaries
        """
        temp_dir = None
        try:
            # Create temporary directory
            temp_dir = tempfile.mkdtemp(prefix="ckfe_zip_")
            
            # Extract ZIP
            logger.info(f"Extracting ZIP file: {zip_path}")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_dir)
            
            # Analyze extracted files
            documents = self.analyze_directory(temp_dir)
            
            return documents
            
        finally:
            # Cleanup temporary directory
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
                logger.info(f"Cleaned up temporary directory: {temp_dir}")
    
    def _extract_metadata(self, content: str, file_path: str, extension: str) -> Dict[str, Any]:
        """
        Extract metadata from code content
        
        Args:
            content: File content
            file_path: Path to file
            extension: File extension
            
        Returns:
            Metadata dictionary
        """
        # No extension (LICENSE, README, GOALS, Makefile, Dockerfile, etc.) → text
        language = self.SUPPORTED_EXTENSIONS.get(extension) or (
            'text' if not extension else 'unknown'
        )
        
        metadata = {
            'file_path': file_path,
            'file_name': os.path.basename(file_path),
            'extension': extension,
            'language': language,
            'lines_of_code': len(content.splitlines()),
            'size_bytes': len(content.encode('utf-8')),
            'category': self._categorize_file(file_path, language),
        }
        
        # Language-specific metadata extraction
        if language in [
            'python', 'javascript', 'typescript', 'java', 'csharp', 'go',
            'vbnet', 'aspnet', 'razor', 'abap', 'rpg', 'jcl', 'pli',
            'plsql', 'sql', 'kotlin', 'scala', 'ruby', 'php', 'rust',
            'powershell', 'wsdl', 'xsd', 'xslt',
        ]:
            metadata.update(self._extract_code_elements(content, language))
        
        return metadata
    
    def _extract_code_elements(self, content: str, language: str) -> Dict[str, Any]:
        """Extract code elements like classes, functions, imports"""
        elements = {
            'classes': [],
            'functions': [],
            'imports': [],
            'comments': 0
        }
        
        # Python
        if language == 'python':
            elements['classes'] = re.findall(r'class\s+(\w+)', content)
            elements['functions'] = re.findall(r'def\s+(\w+)', content)
            elements['imports'] = re.findall(r'(?:from|import)\s+([\w\.]+)', content)
            elements['comments'] = len(re.findall(r'#.*$', content, re.MULTILINE))
        
        # JavaScript/TypeScript
        elif language in ['javascript', 'typescript']:
            elements['classes'] = re.findall(r'class\s+(\w+)', content)
            elements['functions'] = re.findall(r'(?:function|const|let|var)\s+(\w+)\s*[=\(]', content)
            elements['imports'] = re.findall(r'import.*?from\s+[\'"]([^\'"]+)', content)
            elements['comments'] = len(re.findall(r'//.*$|/\*.*?\*/', content, re.MULTILINE | re.DOTALL))
        
        # Java
        elif language == 'java':
            elements['classes'] = re.findall(r'(?:class|interface)\s+(\w+)', content)
            elements['functions'] = re.findall(r'(?:public|private|protected)?\s*(?:static)?\s*\w+\s+(\w+)\s*\(', content)
            elements['imports'] = re.findall(r'import\s+([\w\.]+)', content)
            elements['comments'] = len(re.findall(r'//.*$|/\*.*?\*/', content, re.MULTILINE | re.DOTALL))
        
        # C#
        elif language == 'csharp':
            elements['classes'] = re.findall(r'(?:class|interface|struct)\s+(\w+)', content)
            elements['functions'] = re.findall(r'(?:public|private|protected|internal)?\s*(?:static)?\s*\w+\s+(\w+)\s*\(', content)
            elements['imports'] = re.findall(r'using\s+([\w\.]+)', content)
            elements['comments'] = len(re.findall(r'//.*$|/\*.*?\*/', content, re.MULTILINE | re.DOTALL))
        
        # Go
        elif language == 'go':
            elements['functions'] = re.findall(r'func\s+(?:\(\w+\s+\*?\w+\)\s+)?(\w+)', content)
            elements['imports'] = re.findall(r'import\s+(?:"([^"]+)"|`([^`]+)`)', content)
            elements['comments'] = len(re.findall(r'//.*$|/\*.*?\*/', content, re.MULTILINE | re.DOTALL))

        # VB.NET
        elif language in ('vbnet', 'vba', 'vbscript'):
            elements['classes'] = re.findall(r'(?:Class|Module|Interface)\s+(\w+)', content, re.IGNORECASE)
            elements['functions'] = re.findall(r'(?:Sub|Function|Property\s+Get|Property\s+Set)\s+(\w+)', content, re.IGNORECASE)
            elements['imports'] = re.findall(r'Imports\s+([\w\.]+)', content, re.IGNORECASE)
            elements['comments'] = len(re.findall(r"'.*$|REM\s.*$", content, re.MULTILINE | re.IGNORECASE))

        # ASP.NET / Razor
        elif language in ('aspnet', 'razor'):
            elements['classes'] = re.findall(r'(?:class|interface)\s+(\w+)', content, re.IGNORECASE)
            elements['functions'] = re.findall(r'(?:public|protected|private|async)?\s*\w+\s+(\w+)\s*\(', content)
            elements['imports'] = re.findall(r'using\s+([\w\.]+)', content, re.IGNORECASE)
            # Count Razor @functions / @model directives
            elements['razor_directives'] = re.findall(r'@(\w+)', content)

        # SAP ABAP
        elif language == 'abap':
            elements['classes'] = re.findall(r'CLASS\s+(\w+)\s+DEFINITION', content, re.IGNORECASE)
            elements['functions'] = re.findall(r'(?:FORM|METHOD|FUNCTION)\s+(\w+)', content, re.IGNORECASE)
            elements['imports'] = re.findall(r'INCLUDE\s+(\w+)', content, re.IGNORECASE)
            elements['reports'] = re.findall(r'REPORT\s+(\w+)', content, re.IGNORECASE)
            elements['comments'] = len(re.findall(r'^\*.*$', content, re.MULTILINE))

        # IBM RPG / RPG IV (RPGLE)
        elif language == 'rpg':
            # RPG IV free-format
            elements['functions'] = re.findall(r'(?:dcl-proc|begsr|endsr)\s+(\w+)', content, re.IGNORECASE)
            # RPG III fixed-format C-spec subroutines
            elements['functions'] += re.findall(r'^\s{5}B\s+(\w+)', content, re.MULTILINE)
            elements['classes'] = re.findall(r'dcl-ds\s+(\w+)', content, re.IGNORECASE)  # data structures
            elements['comments'] = len(re.findall(r'^\s*/\s*\*.*$|//.*$', content, re.MULTILINE))

        # IBM JCL
        elif language == 'jcl':
            elements['functions'] = re.findall(r'^//(\w+)\s+EXEC', content, re.MULTILINE)   # steps
            elements['classes'] = re.findall(r'^//(\w+)\s+JOB', content, re.MULTILINE)      # jobs
            elements['imports'] = re.findall(r'PGM=(\w+)', content, re.IGNORECASE)           # programs
            elements['comments'] = len(re.findall(r'^//\*', content, re.MULTILINE))

        # PL/I
        elif language == 'pli':
            elements['functions'] = re.findall(r'(\w+)\s*:\s*PROCEDURE', content, re.IGNORECASE)
            elements['classes'] = re.findall(r'PACKAGE\s+(\w+)', content, re.IGNORECASE)
            elements['imports'] = re.findall(r'%INCLUDE\s+(\w+)', content, re.IGNORECASE)
            elements['comments'] = len(re.findall(r'/\*.*?\*/', content, re.DOTALL))

        # Oracle PL/SQL
        elif language == 'plsql':
            elements['classes'] = re.findall(r'(?:PACKAGE|PACKAGE BODY)\s+(\w+)', content, re.IGNORECASE)
            elements['functions'] = re.findall(r'(?:PROCEDURE|FUNCTION)\s+(\w+)', content, re.IGNORECASE)
            elements['comments'] = len(re.findall(r'--.*$|/\*.*?\*/', content, re.MULTILINE | re.DOTALL))

        # SQL (generic — covers T-SQL, PL/SQL DDL, MySQL)
        elif language == 'sql':
            elements['classes'] = re.findall(r'CREATE\s+(?:TABLE|VIEW)\s+(?:\w+\.)?(\w+)', content, re.IGNORECASE)
            elements['functions'] = re.findall(r'CREATE\s+(?:PROCEDURE|FUNCTION|TRIGGER)\s+(?:\w+\.)?(\w+)', content, re.IGNORECASE)
            elements['imports'] = re.findall(r'USE\s+(\w+)', content, re.IGNORECASE)

        # Kotlin
        elif language == 'kotlin':
            elements['classes'] = re.findall(r'(?:class|object|interface|data class)\s+(\w+)', content, re.IGNORECASE)
            elements['functions'] = re.findall(r'fun\s+(\w+)', content)
            elements['imports'] = re.findall(r'import\s+([\w\.]+)', content)
            elements['comments'] = len(re.findall(r'//.*$|/\*.*?\*/', content, re.MULTILINE | re.DOTALL))

        # Scala
        elif language == 'scala':
            elements['classes'] = re.findall(r'(?:class|object|trait|case class)\s+(\w+)', content)
            elements['functions'] = re.findall(r'def\s+(\w+)', content)
            elements['imports'] = re.findall(r'import\s+([\w\.]+)', content)

        # Ruby
        elif language == 'ruby':
            elements['classes'] = re.findall(r'class\s+(\w+)', content)
            elements['functions'] = re.findall(r'def\s+(\w+)', content)
            elements['imports'] = re.findall(r'require\s+[\'"]([^\'"]+)', content)

        # PHP
        elif language == 'php':
            elements['classes'] = re.findall(r'(?:class|interface|trait)\s+(\w+)', content, re.IGNORECASE)
            elements['functions'] = re.findall(r'function\s+(\w+)', content, re.IGNORECASE)
            elements['imports'] = re.findall(r'(?:use|require|include)\s+[\'"]?([^\'";\s]+)', content)

        # Rust
        elif language == 'rust':
            elements['classes'] = re.findall(r'(?:struct|enum|trait|impl)\s+(\w+)', content)
            elements['functions'] = re.findall(r'fn\s+(\w+)', content)
            elements['imports'] = re.findall(r'use\s+([\w:]+)', content)

        # PowerShell
        elif language == 'powershell':
            elements['functions'] = re.findall(r'function\s+([\w-]+)', content, re.IGNORECASE)
            elements['imports'] = re.findall(r'Import-Module\s+([\w.-]+)', content, re.IGNORECASE)
            elements['comments'] = len(re.findall(r'#.*$', content, re.MULTILINE))

        # WSDL / XSD / XSLT (XML-based schemas)
        elif language in ('wsdl', 'xsd', 'xslt'):
            elements['classes'] = re.findall(r'name=["\'](\w+)["\']', content)
            elements['functions'] = re.findall(r'(?:operation|template)\s+name=["\'](\w+)["\']', content, re.IGNORECASE)

        return elements
    
    def _categorize_file(self, file_path: str, language: str) -> str:
        """Categorize file based on path and language"""
        file_path_lower = file_path.lower()

        # Legacy / mainframe
        if language in ('cobol', 'jcl', 'pli', 'rpg', 'cl', 'tal', 'tacl'):
            return 'backend'

        # SAP
        if language == 'abap':
            return 'backend'

        # .NET backend
        if language in ('python', 'java', 'csharp', 'vbnet', 'go', 'ruby', 'php',
                        'kotlin', 'swift', 'rust', 'scala', 'groovy', 'perl',
                        'powerbuilder', 'pascal', 'plsql', 'objc'):
            return 'backend'

        # ASP.NET / Razor = backend-rendered frontend
        if language in ('aspnet', 'razor'):
            return 'frontend'

        # Frontend JS/TS
        if language in ('javascript', 'typescript', 'vue', 'svelte'):
            return 'frontend'
        if any(x in file_path_lower for x in ('components', 'pages', 'views', 'frontend', 'client')):
            return 'frontend'

        # UI/Styles
        if language in ('html', 'css', 'scss', 'sass', 'less'):
            return 'ui'

        # Database
        if language in ('sql', 'ddl', 'dml') or any(
            x in file_path_lower for x in ('migration', 'schema', 'database', 'db')
        ):
            return 'database'

        # Infrastructure / DevOps
        if language in ('shell', 'powershell', 'batch', 'dockerfile', 'makefile',
                        'terraform', 'bicep'):
            return 'devops'

        # Web service contracts
        if language in ('wsdl', 'xsd', 'xslt', 'wadl'):
            return 'integration'

        # Build/project descriptors
        if language == 'msbuild':
            return 'config'

        # Config / Data
        if language in ('json', 'yaml', 'xml', 'toml', 'ini', 'config'):
            return 'config'

        # Documentation
        if language in ('markdown', 'text', 'restructuredtext', 'asciidoc'):
            return 'documentation'

        return 'other'
    
    def _chunk_content(
        self,
        content: str,
        file_path: str,
        metadata: Dict[str, Any],
        chunk_size: int = 1000,
        overlap: int = 200
    ) -> List[Dict[str, Any]]:
        """
        Split content into overlapping chunks
        
        Args:
            content: File content
            file_path: Path to file
            metadata: File metadata
            chunk_size: Size of each chunk in characters
            overlap: Overlap between chunks
            
        Returns:
            List of chunk dictionaries
        """
        chunks = []
        
        # Split content into chunks
        for i in range(0, len(content), chunk_size - overlap):
            chunk_content = content[i:i + chunk_size]
            
            # Skip very small chunks at the end
            if len(chunk_content) < 100:
                continue
            
            chunk = {
                'content': chunk_content,
                'file_path': file_path,
                'file_name': metadata['file_name'],
                'language': metadata['language'],
                'category': metadata['category'],
                'chunk_index': len(chunks),
                'metadata': metadata
            }
            
            chunks.append(chunk)
        
        # Return chunks, or if content was too small, return at least one chunk
        if chunks:
            return chunks
        else:
            return [{
                'content': content,
                'file_path': file_path,
                'file_name': metadata.get('file_name', file_path),
                'language': metadata.get('language', 'unknown'),
                'category': metadata.get('category', 'other'),
                'chunk_index': 0,
                'metadata': metadata
            }]
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get analysis statistics"""
        return {
            'file_count': self.file_count,
            'total_lines': self.total_lines,
            'total_size_bytes': self.total_size,
            'language_stats': self.language_stats
        }


if __name__ == "__main__":
    # Test the analyzer
    logging.basicConfig(level=logging.INFO)
    
    analyzer = CodeAnalyzer()
    
    # Test directory analysis
    # documents = analyzer.analyze_directory("./test_code")
    
    # Test GitHub analysis
    # documents = analyzer.analyze_github_repo("https://github.com/user/repo")
    
    print("Code analyzer initialized successfully!")
