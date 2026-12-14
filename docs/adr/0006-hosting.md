# 6. Hosting: ECS Fargate, RDS, ElastiCache; Airflow as one task

Date: 2026-12-15. Status: accepted.

## Decision
- Terraform (validated in CI, not applied): VPC, RDS Postgres 17 Multi-AZ with a managed secret, ElastiCache Valkey,
  S3 (versioned, landing to IA after 30 days, feeds expire after 90), ECR, ECS Fargate ARM64 services for the API
  (ALB, CPU autoscaling 2 to 10), workers and Airflow.
- Airflow runs as a single standalone task: one daily DAG does not need MWAA.
- Local and CI use MinIO for S3. MinIO stopped publishing `minio/minio`; the stack uses Chainguard's build.
