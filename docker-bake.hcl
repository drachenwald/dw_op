# Build definition for the dw_op production image.
#   Local:  docker buildx bake --load      (gives ghcr.io/drachenwald/dw_op:local)
#           TAG=test docker buildx bake --load
#   CI:     docker/bake-action, with docker/metadata-action's bake file
#           overriding the tags and labels below.

variable "REGISTRY" {
  default = "ghcr.io"
}

variable "IMAGE" {
  default = "drachenwald/dw_op"
}

variable "TAG" {
  default = "local"
}

group "default" {
  targets = ["op"]
}

# Filled in by docker/metadata-action in CI. The tag here is only the local default.
target "docker-metadata-action" {
  tags = ["${REGISTRY}/${IMAGE}:${TAG}"]
}

target "op" {
  inherits   = ["docker-metadata-action"]
  context    = "."
  dockerfile = "Dockerfile"
}
