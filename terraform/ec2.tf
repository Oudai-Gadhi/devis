resource "aws_security_group" "app" {
  name        = "devis-app"
  description = "Traffic of the EC2 instances"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "The app, only from the load balancer"
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }

  egress {
    description = "HTTPS, to pull the image and read the secret"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "HTTP, because the Ubuntu packages are downloaded on port 80"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical, the company behind Ubuntu

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

# The model used to create each instance
resource "aws_launch_template" "app" {
  name                   = "devis"
  image_id               = data.aws_ami.ubuntu.id
  instance_type          = "t3.micro"
  vpc_security_group_ids = [aws_security_group.app.id]

  iam_instance_profile {
    name = aws_iam_instance_profile.app.name
  }

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  user_data = base64encode(<<-EOF
    #!/bin/bash
    set -e
    apt-get update
    apt-get install -y docker.io
    snap install aws-cli --classic
    umask 077
    /snap/bin/aws secretsmanager get-secret-value --region eu-west-3 \
      --secret-id ${aws_secretsmanager_secret.app.name} \
      --query SecretString --output text > /root/devis.env
    docker run -d --name devis --restart always -p 8000:8000 \
      --env-file /root/devis.env --read-only --cap-drop ALL \
      --security-opt no-new-privileges ${var.image}
  EOF
  )
}

resource "aws_autoscaling_group" "app" {
  name                      = "devis"
  min_size                  = 2
  max_size                  = 3
  vpc_zone_identifier       = aws_subnet.private[*].id
  target_group_arns         = [aws_lb_target_group.app.arn]
  health_check_type         = "ELB"
  health_check_grace_period = 300

  launch_template {
    id      = aws_launch_template.app.id
    version = aws_launch_template.app.latest_version
  }

  # The instances need the internet and the secret when they start
  depends_on = [
    aws_route_table_association.private,
    aws_iam_role_policy.read_secret,
  ]
}

# Adds the third instance when the CPU is above 60 %
resource "aws_autoscaling_policy" "cpu" {
  name                   = "devis-cpu"
  autoscaling_group_name = aws_autoscaling_group.app.name
  policy_type            = "TargetTrackingScaling"

  target_tracking_configuration {
    target_value = 60

    predefined_metric_specification {
      predefined_metric_type = "ASGAverageCPUUtilization"
    }
  }
}

