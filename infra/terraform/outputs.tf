output "alb_dns" { value = aws_lb.api.dns_name }
output "bucket" { value = aws_s3_bucket.data.bucket }
