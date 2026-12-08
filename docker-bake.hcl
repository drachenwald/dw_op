# Build definition for the dw_op production image.
#   Local:  docker buildx bake --load      (gives dw_op:local)
#   CI:     docker/bake-action, with docker/metadata-action's bake file
#           overriding the tags and labels below.

group "default" {
  targets = ["op"]
}

# Filled in by docker/metadata-action in CI. The tag here is only the local default.
target "docker-metadata-action" {
  tags = ["dw_op:local"]
}

target "op" {
  inherits   = ["docker-metadata-action"]
  context    = "."
  dockerfile = "Dockerfile"
}
