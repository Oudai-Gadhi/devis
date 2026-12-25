# The value is added by hand in AWS, never in this code
resource "aws_secretsmanager_secret" "app" {
  name = "devis-secrets"
}

# Only EC2 can take this role
resource "aws_iam_role" "app" {
  name = "devis-ec2"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

# One right only: read this secret
resource "aws_iam_role_policy" "read_secret" {
  name = "read-devis-secret"
  role = aws_iam_role.app.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = aws_secretsmanager_secret.app.arn
    }]
  })
}

resource "aws_iam_instance_profile" "app" {
  name = "devis-ec2"
  role = aws_iam_role.app.name
}
