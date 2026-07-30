#!/bin/bash

SKILLS_FLAGS="-y --agent claude-code "
FAILED=()

run_skill() {
  local label="$1"
  local repo="$2"
  local skill="$3"
  echo "  [installing] $label..."
  if npx -y skills add "$repo" --skill "$skill" $SKILLS_FLAGS; then
    echo "  [ok]  $label"
  else
    echo "  [FAIL] $label"
    FAILED+=("$label")
  fi
}

echo "Installing skills..."
echo ""

# ─── Frontend ───────────────────────────────────────────────────────────────
run_skill "frontend-design"                   https://github.com/anthropics/skills              frontend-design
run_skill "find-skills"                       https://github.com/vercel-labs/skills             find-skills
run_skill "agent-browser"                     https://github.com/vercel-labs/agent-browser      agent-browser
run_skill "vercel-react-best-practices"       https://github.com/vercel-labs/agent-skills       vercel-react-best-practices
run_skill "vercel-react-view-transitions"     https://github.com/vercel-labs/agent-skills       vercel-react-view-transitions
run_skill "vercel-composition-patterns"       https://github.com/vercel-labs/agent-skills       vercel-composition-patterns

# ─── React ─────────────────────────────────────────────────────────────────
run_skill "react-useeffect"                   https://github.com/softaworks/agent-toolkit       react-useeffect
run_skill "react-router-v7"                   https://github.com/existential-birds/beagle       react-router-v7
run_skill "react-testing-patterns"            https://github.com/hieutrtr/ai1-skills            react-testing-patterns
run_skill "ui-ux-pro-max-skill"               https://github.com/aradotso/trending-skills       ui-ux-pro-max-skill

# ─── Code Quality ────────────────────────────────────────────────────────────
run_skill "code-reviewer"                     https://github.com/google-gemini/gemini-cli       code-reviewer
run_skill "test-driven-development"           https://github.com/obra/superpowers               test-driven-development
run_skill "typescript-advanced-types"         https://github.com/wshobson/agents                typescript-advanced-types
run_skill "refactor"                          https://github.com/github/awesome-copilot         refactor
run_skill "refactor-plan"                     https://github.com/github/awesome-copilot         refactor-plan
run_skill "refactor-method-complexity-reduce" https://github.com/github/awesome-copilot         refactor-method-complexity-reduce

# ─── Development ────────────────────────────────────────────────────────────
run_skill "using-git-worktrees"               https://github.com/obra/superpowers               using-git-worktrees
run_skill "e2e-testing-patterns"              https://github.com/wshobson/agents                e2e-testing-patterns
run_skill "javascript-testing-patterns"       https://github.com/wshobson/agents                javascript-testing-patterns
run_skill "context7"                          https://github.com/intellectronica/agent-skills   context7
run_skill "playwright-generate-test"          https://github.com/github/awesome-copilot         playwright-generate-test
run_skill "playwright-best-practices"         https://github.com/currents-dev/playwright-best-practices-skill   playwright-best-practices

npx -y @tech-leads-club/agent-skills install --skill chrome-devtools
npx -y @tech-leads-club/agent-skills install --skill playwright-skill

echo ""

if [ ${#FAILED[@]} -eq 0 ]; then
  echo "All skills installed successfully."
else
  echo "Done with ${#FAILED[@]} failure(s):"
  for f in "${FAILED[@]}"; do
    echo "  - $f"
  done
  exit 1
fi
