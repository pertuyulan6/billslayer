resource "aws_instance" "api_server" {
  ami           = "ami-0123456789abcdef0"
  instance_type = "m5.2xlarge"
  tags = {
    Name        = "api-server"
    Environment = "prod"
  }
}

resource "aws_instance" "batch_worker_a" {
  ami           = "ami-0123456789abcdef0"
  instance_type = "m5.2xlarge"
  tags = {
    Name        = "batch-worker-a"
    Environment = "dev"
  }
}

resource "aws_instance" "batch_worker_b" {
  ami           = "ami-0123456789abcdef0"
  instance_type = "m5.xlarge"
  tags = {
    Name        = "batch-worker-b"
    Environment = "dev"
  }
}
