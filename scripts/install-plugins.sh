#!/bin/bash

FAILED=()

run_plugin() {
  local label="$1"
  local marketplace="$2"
  local source="$3"
  local plugin="$4"
  echo "  [installing] $label..."
  if claude plugin marketplace add "$source" && claude plugin install "$plugin@$marketplace"; then
    echo "  [ok]  $label"
  else
    echo "  [FAIL] $label"
    FAILED+=("$label")
  fi
}

echo "Installing plugins..."
echo ""

run_plugin "caveman"         caveman         https://github.com/JuliusBrussee/caveman                     caveman
run_plugin "ponytail"        ponytail        https://github.com/DietrichGebert/ponytail                  ponytail
run_plugin "build-agents-sdd" build-agents-sdd git@code.devsnc.com:dev/build-agents-sdd.git               build-agents-sdd

echo ""

if [ ${#FAILED[@]} -eq 0 ]; then
  echo "All plugins installed successfully."
else
  echo "Done with ${#FAILED[@]} failure(s):"
  for f in "${FAILED[@]}"; do
    echo "  - $f"
  done
  exit 1
fi
