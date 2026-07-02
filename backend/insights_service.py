"""
Insights Service - Code Analysis and Recommendations
Provides code hotspots, DB optimization, and modernization recommendations
"""

from typing import List, Dict, Any
import logging
import re
from collections import Counter, defaultdict

logger = logging.getLogger(__name__)


class InsightsService:
    """Service for generating project insights and recommendations"""
    
    def __init__(self):
        pass
    
    def analyze_project(
        self,
        project_id: str,
        chunks: List[Any]
    ) -> Dict[str, Any]:
        """
        Analyze project and generate insights
        
        Args:
            project_id: Project ID
            chunks: Document chunks from codebase
            
        Returns:
            Dictionary with insights
        """
        try:
            # Analyze code complexity
            code_hotspots = self.analyze_code_complexity(chunks)
            
            # Analyze database
            db_optimizations = self.analyze_database_optimization(chunks)
            
            # Generate modernization recommendations
            modernization = self.recommend_modernization(chunks)
            
            # Analyze tech stack
            tech_stack = self.analyze_tech_stack(chunks)
            
            return {
                'code_hotspots': code_hotspots,
                'db_optimizations': db_optimizations,
                'modernization_recommendations': modernization,
                'tech_stack': tech_stack
            }
            
        except Exception as e:
            logger.error(f"Error analyzing project: {str(e)}")
            return self._get_default_insights()
    
    # ==================== CODE COMPLEXITY ANALYSIS ====================
    
    def analyze_code_complexity(self, chunks: List[Any]) -> List[Dict[str, Any]]:
        """
        Identify code hotspots based on complexity.

        Returns list of hotspots with fields matching the frontend contract:
        - file_path: representative file or module path
        - complexity: score 0-100
        - recommendation: human-readable action to take
        - files: number of files in module
        - lines: lines of code
        - issues: list of detected issues
        """
        hotspots = []

        # Group chunks by top-level module/directory
        modules = defaultdict(lambda: {'files': set(), 'lines': 0, 'content': [], 'paths': []})

        for chunk in chunks:
            file_path = getattr(chunk, 'file_path', '')
            content = getattr(chunk, 'content', '')

            if '/' in file_path:
                module = file_path.split('/')[0]
            elif '\\' in file_path:
                module = file_path.split('\\')[0]
            else:
                module = file_path or 'Root'

            modules[module]['files'].add(file_path)
            modules[module]['lines'] += len(content.split('\n'))
            modules[module]['content'].append(content)
            modules[module]['paths'].append(file_path)

        for module_name, module_data in modules.items():
            complexity_score = self._calculate_complexity_score(module_data)
            issues = self._identify_code_issues(module_data)

            # Build a human-readable recommendation from the detected issues
            if complexity_score >= 75:
                recommendation = f"Critical complexity — refactor before migration. Issues: {'; '.join(issues[:2]) if issues else 'deep nesting, many branches'}"
            elif complexity_score >= 50:
                recommendation = f"High complexity — break into smaller units. Issues: {'; '.join(issues[:2]) if issues else 'large methods, many conditionals'}"
            elif complexity_score >= 25:
                recommendation = f"Moderate complexity — add unit tests before changing. {issues[0] if issues else ''}"
            else:
                recommendation = f"Low complexity — safe to migrate. {issues[0] if issues else 'No major issues detected'}"

            # Use the most representative file path for display
            representative_path = module_name if module_name != 'Root' else (module_data['paths'][0] if module_data['paths'] else 'Root')

            hotspots.append({
                'file_path': representative_path,
                'complexity': complexity_score,
                'recommendation': recommendation.strip(),
                'files': len(module_data['files']),
                'lines': module_data['lines'],
                'issues': issues,
            })

        hotspots.sort(key=lambda x: x['complexity'], reverse=True)
        return hotspots[:10]
    
    def _calculate_complexity_score(self, module_data: Dict[str, Any]) -> int:
        """Calculate complexity score for a module (0-100)"""
        score = 0
        full_content = '\n'.join(module_data['content'])
        
        # Factor 1: Lines of code (normalized)
        lines = module_data['lines']
        if lines > 5000:
            score += 30
        elif lines > 2000:
            score += 20
        elif lines > 1000:
            score += 10
        
        # Factor 2: Cyclomatic complexity indicators
        # Count conditionals
        conditionals = len(re.findall(r'\b(if|else|switch|case|while|for)\b', full_content))
        if conditionals > 100:
            score += 25
        elif conditionals > 50:
            score += 15
        elif conditionals > 20:
            score += 8
        
        # Factor 3: Nested levels (approximate)
        max_indent = 0
        for line in full_content.split('\n'):
            indent = len(line) - len(line.lstrip())
            max_indent = max(max_indent, indent)
        
        if max_indent > 32:  # Very deep nesting
            score += 20
        elif max_indent > 16:
            score += 10
        
        # Factor 4: Number of functions/methods
        functions = len(re.findall(r'\bfunction\b|\bdef\b|\bpublic\s+\w+\s+\w+\(', full_content))
        if functions > 50:
            score += 15
        elif functions > 25:
            score += 8
        
        # Factor 5: File count
        if len(module_data['files']) > 20:
            score += 10
        elif len(module_data['files']) > 10:
            score += 5
        
        return min(score, 100)
    
    def _identify_code_issues(self, module_data: Dict[str, Any]) -> List[str]:
        """Identify potential code issues"""
        issues = []
        full_content = '\n'.join(module_data['content'])
        
        # Check for common issues
        if 'TODO' in full_content or 'FIXME' in full_content:
            issues.append("Contains TODO/FIXME comments")
        
        if len(re.findall(r'\btry\b', full_content)) < 2 and module_data['lines'] > 500:
            issues.append("Limited error handling")
        
        if 'console.log' in full_content or 'print(' in full_content:
            issues.append("Contains debug statements")
        
        # Check for long methods
        method_blocks = re.findall(r'(function|def|public\s+\w+)\s+\w+[^{]*{[^}]{500,}', full_content, re.DOTALL)
        if len(method_blocks) > 5:
            issues.append("Contains long methods (>500 chars)")
        
        # Check for code duplication indicators
        lines = full_content.split('\n')
        unique_lines = set(line.strip() for line in lines if line.strip())
        if len(lines) > 100 and len(unique_lines) / len(lines) < 0.7:
            issues.append("Potential code duplication")
        
        return issues[:5]  # Limit to 5 issues
    
    # ==================== DATABASE OPTIMIZATION ====================
    
    def analyze_database_optimization(self, chunks: List[Any]) -> List[Dict[str, Any]]:
        """
        Analyze database for optimization opportunities
        
        Returns list of suggestions with:
        - type: warning, info, success
        - title: Issue title
        - impact: Description of impact
        - recommendation: What to do
        """
        suggestions = []
        
        # Filter for database-related chunks
        db_chunks = [
            chunk for chunk in chunks
            if getattr(chunk, 'language', '') in ['sql', 'plsql', 'tsql'] or
            'database' in getattr(chunk, 'file_path', '').lower()
        ]
        
        if not db_chunks:
            return [{
                'type': 'info',
                'issue': 'No database files detected',
                'impact': 'low',
                'recommendation': 'Add SQL schema files (.sql, .ddl, stored procedures) for database analysis'
            }]
        
        # Analyze SQL code
        all_sql = '\n'.join([getattr(chunk, 'content', '') for chunk in db_chunks])
        
        # Check 1: Missing indexes
        table_scans = re.findall(r'FROM\s+(\w+)', all_sql, re.IGNORECASE)
        where_clauses = re.findall(r'WHERE\s+(\w+)', all_sql, re.IGNORECASE)
        
        if table_scans and where_clauses:
            # Find frequently queried tables
            table_counts = Counter(table_scans)
            where_counts = Counter(where_clauses)
            
            for table, count in table_counts.most_common(3):
                if count > 5:  # Frequently queried
                    suggestions.append({
                        'type': 'warning',
                        'issue': f'Missing index on table: {table}',
                        'impact': 'high',
                        'recommendation': f'Table "{table}" is queried {count} times. Add an index on the most-filtered column: CREATE INDEX idx_{table}_col ON {table}(column_name)'
                    })

        # Check 2: Large table detection
        create_table_matches = re.findall(
            r'CREATE\s+TABLE\s+(\w+)',
            all_sql,
            re.IGNORECASE
        )

        if len(create_table_matches) > 10:
            suggestions.append({
                'type': 'info',
                'issue': f'Large schema — {len(create_table_matches)} tables detected',
                'impact': 'medium',
                'recommendation': 'Consider data partitioning or archiving strategies for large tables to improve query performance'
            })

        # Check 3: Normalization
        column_pattern = re.findall(r'(\w+)\s+(VARCHAR|INT|DATE|DECIMAL)', all_sql, re.IGNORECASE)
        column_names = [col[0] for col in column_pattern]
        duplicate_columns = [col for col, count in Counter(column_names).items() if count > 5]

        if duplicate_columns:
            suggestions.append({
                'type': 'info',
                'issue': f'Potential denormalization: {", ".join(duplicate_columns[:3])} repeated across tables',
                'impact': 'medium',
                'recommendation': 'Review schema normalization to reduce data redundancy and improve consistency'
            })

        # Check 4: Foreign key constraints
        fk_count = len(re.findall(r'FOREIGN\s+KEY', all_sql, re.IGNORECASE))
        table_count = len(create_table_matches)

        if table_count > 5 and fk_count < 3:
            suggestions.append({
                'type': 'warning',
                'issue': f'Limited foreign key constraints ({fk_count} found for {table_count} tables)',
                'impact': 'high',
                'recommendation': 'Add FOREIGN KEY constraints to enforce referential integrity and prevent orphaned records'
            })
        
        # Check 5: Query optimization
        select_star = len(re.findall(r'SELECT\s+\*', all_sql, re.IGNORECASE))
        if select_star > 5:
            suggestions.append({
                'type': 'warning',
                'issue': f'SELECT * used {select_star} times',
                'impact': 'high',
                'recommendation': f'Replace SELECT * with explicit column lists. Fetching all columns increases network I/O and prevents index-only scans ({select_star} occurrences found)'
            })
        
        return suggestions[:10]  # Limit to 10 suggestions
    
    # ==================== MODERNIZATION RECOMMENDATIONS ====================
    
    def recommend_modernization(self, chunks: List[Any]) -> List[Dict[str, Any]]:
        """
        Generate modernization recommendations based on the actual detected tech stack.

        Returns list of dicts with:
          category, current, recommended, priority, effort
        """
        recommendations = []

        tech_analysis = self.analyze_tech_stack(chunks)
        languages_raw = tech_analysis.get('languages', [])  # list of {language, file_count}
        frameworks = [f.lower() for f in tech_analysis.get('frameworks', [])]
        databases = [d.lower() for d in tech_analysis.get('databases', [])]
        cloud_services = [c.lower() for c in tech_analysis.get('cloud_services', [])]

        lang_names = [l.get('language', '').lower() for l in languages_raw]
        file_count = len(chunks)
        full_content_lower = ' '.join(getattr(c, 'content', '') for c in chunks).lower()

        # ── helpers ──────────────────────────────────────────────────────────
        def has_any(needles, haystack):
            return any(n in haystack for n in needles)

        legacy_langs = [l for l in lang_names if l in ('vb', 'vbnet', 'cobol', 'fortran', 'rpg', 'rpgle', 'abap', 'asp')]
        db_chunks = [c for c in chunks if getattr(c, 'language', '') in ('sql', 'plsql', 'tsql')]
        controller_count = sum(1 for c in chunks if 'controller' in getattr(c, 'file_path', '').lower())
        service_count = sum(1 for c in chunks if 'service' in getattr(c, 'file_path', '').lower())
        test_count = sum(1 for c in chunks if any(k in getattr(c, 'file_path', '').lower() for k in ('test', 'spec', '__tests__')))
        has_docker = 'dockerfile' in full_content_lower or 'docker-compose' in full_content_lower
        has_ci = has_any(('.github/workflows', 'azure-pipelines', 'jenkinsfile', '.circleci'), full_content_lower)
        has_auth = has_any(('jwt', 'oauth', 'bearer', 'authenticate', 'authorization'), full_content_lower)
        has_logging = has_any(('logging', 'log4', 'serilog', 'winston', 'pino', 'nlog'), full_content_lower)
        is_dotnet = has_any(('csharp', '.net', 'aspnet'), lang_names + frameworks)
        is_java = 'java' in lang_names or has_any(('spring', 'springboot', 'jakarta'), frameworks)
        is_node = has_any(('javascript', 'typescript'), lang_names) and has_any(('express', 'nestjs', 'node'), frameworks + full_content_lower.split())
        is_python = 'python' in lang_names
        uses_sqlserver = has_any(('sql server', 'mssql', 'tsql'), databases + [full_content_lower[:500]])
        uses_oracle = 'oracle' in databases or 'plsql' in lang_names

        # ── 1. Legacy platform migration ─────────────────────────────────────
        if legacy_langs:
            lang_str = ', '.join(l.upper() for l in legacy_langs)
            if 'cobol' in legacy_langs or 'rpg' in legacy_langs or 'abap' in legacy_langs:
                target = 'Java (Spring Boot) or .NET 8 + Azure App Service — preserve business logic via strangler-fig pattern'
                effort = '16–24 weeks'
            else:
                target = '.NET 8 / ASP.NET Core + Azure App Service with automated VB→C# migration tooling'
                effort = '12–18 weeks'
            recommendations.append({
                'category': 'Platform — Legacy Language Migration',
                'current': f'Legacy stack ({lang_str}) across {file_count} files — limited talent pool, no modern tooling support, maintenance risk',
                'recommended': target,
                'priority': 'high',
                'effort': effort,
            })

        # ── 2. Microservices / modular decomposition ──────────────────────────
        if file_count > 50 and (controller_count > 3 or service_count > 3):
            domain_hint = f'{controller_count} controllers / {service_count} service files identified as decomposition candidates'
            if is_dotnet:
                target_platform = '.NET 8 Minimal APIs on Azure Container Apps with Azure Service Bus for async messaging'
            elif is_java:
                target_platform = 'Spring Boot microservices on Azure Kubernetes Service (AKS) with Apache Kafka'
            elif is_node:
                target_platform = 'NestJS microservices on Azure Container Apps with Azure Service Bus'
            elif is_python:
                target_platform = 'FastAPI services on Azure Container Apps with Azure Service Bus'
            else:
                target_platform = 'Docker-containerised services on Azure Kubernetes Service (AKS) with a message broker'
            recommendations.append({
                'category': 'Architecture — Microservices Decomposition',
                'current': f'Monolith: {file_count} files, {domain_hint} — tight coupling, single deployment unit, scaling constraints',
                'recommended': target_platform,
                'priority': 'high',
                'effort': '10–16 weeks',
            })

        # ── 3. Database modernization ─────────────────────────────────────────
        if db_chunks or uses_sqlserver or uses_oracle:
            table_count = len(re.findall(r'CREATE\s+TABLE', ' '.join(getattr(c, 'content', '') for c in db_chunks), re.IGNORECASE))
            sp_count = len(re.findall(r'CREATE\s+(PROCEDURE|PROC|FUNCTION)', ' '.join(getattr(c, 'content', '') for c in db_chunks), re.IGNORECASE))
            if uses_oracle:
                target_db = 'Azure Database for PostgreSQL Flexible Server (pg_oracle compatibility) + Azure Data Factory for ETL migration'
            elif uses_sqlserver:
                target_db = 'Azure SQL Database Hyperscale for OLTP + Azure Synapse Analytics for reporting workloads'
            else:
                target_db = 'Azure Database for PostgreSQL / MySQL Flexible Server with read replicas and auto-backups'
            current_desc = f'On-premise DB: {table_count} tables, {sp_count} stored procedures — manual backups, no elastic scaling, limited observability'
            recommendations.append({
                'category': 'Data — Database Modernization',
                'current': current_desc,
                'recommended': f'{target_db} + Azure Data Factory for ETL + Azure Monitor for query performance insights',
                'priority': 'medium',
                'effort': '8–14 weeks',
            })

        # ── 4. API gateway & security ─────────────────────────────────────────
        if controller_count > 0:
            auth_status = 'auth patterns detected' if has_auth else 'no centralised auth detected — security risk'
            recommendations.append({
                'category': 'Integration — API Gateway & Security',
                'current': f'{controller_count} direct API endpoint(s) — {auth_status}, no rate limiting, no versioning, no observability',
                'recommended': 'Azure API Management with OpenAPI/Swagger contracts, OAuth 2.0 + Azure AD B2C, JWT validation policy, rate limiting, and Application Insights integration',
                'priority': 'medium' if has_auth else 'high',
                'effort': '5–8 weeks',
            })

        # ── 5. Observability & logging ────────────────────────────────────────
        if not has_logging or not has_docker:
            missing = []
            if not has_logging:
                missing.append('structured logging')
            if not has_docker:
                missing.append('containerisation')
            if not has_ci:
                missing.append('CI/CD pipeline')
            recommendations.append({
                'category': 'Observability & DevOps',
                'current': f'Missing: {", ".join(missing)} — no distributed tracing, manual deployments, reactive incident response',
                'recommended': 'OpenTelemetry + Azure Application Insights for distributed tracing; Docker + GitHub Actions / Azure DevOps for CI/CD; Terraform for Infrastructure as Code',
                'priority': 'high',
                'effort': '4–7 weeks',
            })
        else:
            # Has logging and docker — still recommend CI/CD if missing
            if not has_ci:
                recommendations.append({
                    'category': 'DevOps — CI/CD Automation',
                    'current': 'No automated pipeline detected — manual deployments, slow release cycles, error-prone rollbacks',
                    'recommended': 'GitHub Actions or Azure DevOps Pipelines with automated unit/integration tests, Docker image build, and blue/green deployments',
                    'priority': 'high',
                    'effort': '3–5 weeks',
                })

        # ── 6. Test coverage ──────────────────────────────────────────────────
        if test_count < max(3, file_count // 20):
            recommendations.append({
                'category': 'Quality — Test Automation',
                'current': f'Only {test_count} test file(s) for {file_count} source files — high regression risk during migration, no safety net',
                'recommended': 'Target ≥ 70% unit-test coverage using the appropriate framework (xUnit/.NET, JUnit/Java, pytest/Python, Jest/Node) before beginning migration to prevent regressions',
                'priority': 'high',
                'effort': '4–8 weeks',
            })

        # ── 7. Frontend modernisation ─────────────────────────────────────────
        has_old_frontend = has_any(('webforms', 'aspx', '.jsp', 'jquery', 'angularjs'), full_content_lower)
        if has_old_frontend:
            recommendations.append({
                'category': 'Frontend — UI Modernisation',
                'current': 'Legacy web UI (WebForms / JSP / AngularJS / jQuery) — poor mobile experience, limited component reuse, slow page loads',
                'recommended': 'React 18 + TypeScript + Vite + TailwindCSS hosted on Azure Static Web Apps with Azure CDN — component library (shadcn/ui or MUI)',
                'priority': 'medium',
                'effort': '8–14 weeks',
            })

        # Ensure at least one recommendation is always returned
        if not recommendations:
            recommendations.append({
                'category': 'DevOps — CI/CD & Cloud Readiness',
                'current': f'Project with {file_count} files — assess deployment pipeline, monitoring, and scalability requirements',
                'recommended': 'Containerise with Docker, deploy to Azure App Service or Azure Container Apps, add GitHub Actions CI/CD and Application Insights monitoring',
                'priority': 'medium',
                'effort': '4–6 weeks',
            })

        return recommendations
    
    def _identify_microservice_candidates(self, chunks: List[Any]) -> List[Dict[str, Any]]:
        """Identify potential microservices from code structure"""
        candidates = []
        
        # Group by module/domain
        modules = defaultdict(list)
        for chunk in chunks:
            file_path = getattr(chunk, 'file_path', '')
            if '/' in file_path:
                module = file_path.split('/')[0]
                modules[module].append(chunk)
        
        # Analyze each module
        for module_name, module_chunks in modules.items():
            # Skip small modules
            if len(module_chunks) < 5:
                continue
            
            # Determine if it's a good service candidate
            reasons = []
            
            # Check for independent data
            has_models = any('model' in getattr(c, 'file_path', '').lower() for c in module_chunks)
            if has_models:
                reasons.append('Independent data model')
            
            # Check for API endpoints
            has_controllers = any('controller' in getattr(c, 'file_path', '').lower() for c in module_chunks)
            if has_controllers:
                reasons.append('Has API endpoints')
            
            # Check for business logic
            has_services = any('service' in getattr(c, 'file_path', '').lower() for c in module_chunks)
            if has_services:
                reasons.append('Distinct business logic')
            
            if len(reasons) >= 2:
                candidates.append({
                    'name': f'{module_name.title()} Service',
                    'description': ', '.join(reasons),
                    'files': len(module_chunks)
                })
        
        return candidates[:5]  # Top 5 candidates
    
    # ==================== TECH STACK ANALYSIS ====================
    
    def analyze_tech_stack(self, chunks: List[Any]) -> Dict[str, Any]:
        """Analyze technology stack used in the project"""
        languages = Counter()
        frameworks = set()
        databases = set()
        cloud_services = set()
        
        for chunk in chunks:
            language = getattr(chunk, 'language', '')
            content = getattr(chunk, 'content', '').lower()
            file_path = getattr(chunk, 'file_path', '').lower()
            
            # Count languages
            if language:
                languages[language] += 1
            
            # Detect frameworks
            framework_patterns = {
                'react': r'import.*react',
                'angular': r'@angular',
                'vue': r'import.*vue',
                'express': r'express\(',
                'django': r'from django',
                'flask': r'from flask',
                '.net': r'using System|namespace \w+',
                'spring': r'@SpringBoot|import org.springframework'
            }
            
            for framework, pattern in framework_patterns.items():
                if re.search(pattern, content):
                    frameworks.add(framework.title())
            
            # Detect databases
            db_keywords = {
                'SQL Server': ['sql server', 'mssql', 'tsql'],
                'PostgreSQL': ['postgresql', 'postgres', 'psql'],
                'MySQL': ['mysql', 'mariadb'],
                'MongoDB': ['mongodb', 'mongoose'],
                'Oracle': ['oracle', 'plsql'],
                'Redis': ['redis'],
                'Elasticsearch': ['elasticsearch']
            }
            
            for db_name, keywords in db_keywords.items():
                if any(kw in content or kw in file_path for kw in keywords):
                    databases.add(db_name)
            
            # Detect cloud services
            cloud_keywords = {
                'Azure': ['azure', 'microsoft.azure'],
                'AWS': ['aws', 'amazon.aws', 'boto3'],
                'Google Cloud': ['google.cloud', 'gcp'],
                'Heroku': ['heroku'],
                'Vercel': ['vercel']
            }
            
            for cloud, keywords in cloud_keywords.items():
                if any(kw in content for kw in keywords):
                    cloud_services.add(cloud)
        
        # Get top languages
        top_languages = [
            {'language': lang, 'file_count': count}
            for lang, count in languages.most_common(5)
        ]
        
        return {
            'languages': top_languages,
            'frameworks': list(frameworks),
            'databases': list(databases),
            'cloud_services': list(cloud_services) if cloud_services else ['On-Premise'],
            'total_files': len(chunks)
        }
    
    # ==================== DEFAULT INSIGHTS ====================
    
    def _get_default_insights(self) -> Dict[str, Any]:
        """Return default insights when analysis fails"""
        return {
            'code_hotspots': [
                {
                    'file_path': 'Unable to analyze',
                    'complexity': 0,
                    'files': 0,
                    'lines': 0,
                    'issues': ['Analysis error occurred'],
                    'recommendation': 'Upload source files to enable analysis',
                }
            ],
            'db_optimizations': [
                {
                    'type': 'info',
                    'issue': 'Analysis unavailable',
                    'impact': 'low',
                    'recommendation': 'Review database schema manually'
                }
            ],
            'modernization_recommendations': [
                {
                    'category': 'General Modernization',
                    'current': 'Codebase not yet analyzed',
                    'recommended': 'Upload source files to generate specific recommendations',
                    'priority': 'medium',
                    'effort': '4–6 weeks',
                }
            ],
            'tech_stack': {
                'languages': [],
                'frameworks': [],
                'databases': [],
                'cloud_services': ['Unknown'],
                'total_files': 0
            }
        }
