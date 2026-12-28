#!/bin/sh
# Makes the coverage and mutation reports of one example in Docker. Nothing is installed on this
# machine, and the reports land in the folder of the example.
#   ./run.sh javascript|php|java|python
set -eu
cd "$(dirname "$0")"

case "${1:-}" in
  javascript)
    image=node:22 reports="coverage/lcov.info reports/mutation/mutation.json"
    command="npm ci --no-audit --no-fund && npm test && npm run mutation" ;;
  php)
    image=mutov-example-php reports="build/clover.xml build/infection.html"
    docker build -q -t "$image" - < php/Dockerfile
    command="composer install --no-interaction --no-progress && vendor/bin/phpunit --coverage-clover build/clover.xml && vendor/bin/infection" ;;
  java)
    image=maven:3-eclipse-temurin-21 reports="target/site/jacoco/jacoco.xml target/pit-reports/mutations.xml"
    command="mvn -B -ntp test org.pitest:pitest-maven:mutationCoverage" ;;
  python)
    image=python:3.13-slim reports="coverage.lcov mutants/src"
    command="pip install -q --root-user-action=ignore -r requirements.txt && coverage run -m pytest -q && coverage lcov && mutmut run" ;;
  *)
    echo "Usage: $0 javascript|php|java|python" >&2
    exit 2 ;;
esac

# The work happens inside the container: shared folders can be so slow that mutants time out.
docker run --rm -v "$PWD/$1:/example" -e CI=1 "$image" sh -euc "
  mkdir -p /work && cd /example && tar cf - --exclude=node_modules --exclude=vendor --exclude=target --exclude=mutants . | tar xf - -C /work
  cd /work
  $command
  tar cf - --exclude=__pycache__ $reports | tar xf - -C /example
"
echo
echo "The reports are ready. Now run:"
echo "  mutov --root $PWD/$1"
