#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
printf '#!/usr/bin/env bash\nexec scripts/check_no_data.sh\n' > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit scripts/check_no_data.sh
echo "pre-commit hook installed."
