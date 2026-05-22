resource "aws_db_instance" "analytics" {
  identifier        = "analytics"
  instance_class    = "db.r5.4xlarge"
  allocated_storage = 200
  engine            = "postgres"
  tags = {
    Environment = "staging"
  }
}
