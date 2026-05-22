resource "aws_nat_gateway" "primary" {
  allocation_id = "eipalloc-abc"
  subnet_id     = "subnet-abc"
}
