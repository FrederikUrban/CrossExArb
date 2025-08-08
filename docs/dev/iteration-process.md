# Iteration Process for V7 Development

**Parent:** [ROOT_PROMPT.md](../../ROOT_PROMPT.md)  
**Created:** 2025-07-25  
**Last Updated:** 2025-07-25  
**Status:** Final

## Purpose
Define the iterative development workflow for the V7 project, ensuring consistent progress tracking and documentation updates.

## Iteration Steps

### 1. Planning Phase
**Duration:** 1-2 days
- Review ROOT_PROMPT.md for current project status
- Create/update sprint document in `/docs/project/sprints/`
- Define iteration goals and success criteria
- Update roadmap.md with iteration objectives

### 2. Design & Documentation
**Duration:** 2-3 days
- Create/update architecture documents
- Write API specifications before implementation
- Document decisions in `/docs/project/decisions/`
- Link all new docs back to ROOT_PROMPT.md

### 3. Implementation
**Duration:** 5-10 days
- Follow documented designs
- Create feature branches for each component
- Update implementation docs as you build
- Reference docs using format: `docs/api/endpoints.md:45`

### 4. Testing & Validation
**Duration:** 2-3 days
- Execute test plans from `/docs/dev/testing.md`
- Document test results
- Update API examples with real responses
- Validate against iteration goals

### 5. Documentation Update
**Duration:** 1 day
- Update all affected documents
- Ensure all links are working
- Update ROOT_PROMPT.md status
- Archive outdated documents

### 6. Review & Retrospective
**Duration:** 1 day
- Create retrospective doc: `/docs/meetings/YYYY-MM-DD-retrospective.md`
- Update changelog.md
- Plan next iteration improvements
- Update project status in ROOT_PROMPT.md

## Document Update Workflow

### Before Starting Work
```bash
# Check current status
cat ROOT_PROMPT.md | grep "Current Phase"
# Review relevant docs
find docs/ -name "*.md" -mtime -7  # Recently modified
```

### During Development
1. Update status in relevant docs
2. Create decision records for major changes
3. Keep meeting notes in `/docs/meetings/`
4. Update component documentation immediately

### After Completing Features
1. Update all affected documentation
2. Ensure cross-references are accurate
3. Update ROOT_PROMPT.md with new document links
4. Archive superseded documents

## Iteration Tracking Template

Create a new file for each iteration:
`/docs/project/iterations/iteration-XX.md`

```markdown
# Iteration XX: [Title]

**Parent:** [ROOT_PROMPT.md](../../../ROOT_PROMPT.md)  
**Started:** YYYY-MM-DD  
**Completed:** YYYY-MM-DD  
**Status:** Planning/Active/Complete

## Goals
- [ ] Goal 1
- [ ] Goal 2
- [ ] Goal 3

## Deliverables
- [ ] Feature A (links to docs)
- [ ] API Endpoint B (links to docs)
- [ ] Documentation C

## Progress Log
| Date | Progress | Blockers |
|------|----------|----------|
| YYYY-MM-DD | Started implementation | None |

## Outcomes
- Result 1
- Result 2
- Lessons learned

## Next Steps
- Link to next iteration
```

## Best Practices

### 1. Document-First Development
- Write documentation before code
- Update docs immediately when changes occur
- Use documentation as source of truth

### 2. Consistent Linking
- Always link back to ROOT_PROMPT.md
- Cross-reference related documents
- Use relative paths for internal links

### 3. Version Control Integration
```bash
# Commit message format
git commit -m "iteration-XX: Update component Y docs

- Updated architecture/components.md
- Added new API endpoint to api/endpoints.md
- Linked from ROOT_PROMPT.md"
```

### 4. Regular Synchronization
- Daily: Update task status
- Weekly: Review and update ROOT_PROMPT.md
- Per iteration: Archive outdated docs

## Tools for Iteration

### Progress Tracking
```bash
# Find recently modified docs
find docs/ -name "*.md" -mtime -1

# Check for broken links
grep -r "\.md)" docs/ | grep -v "ROOT_PROMPT.md"

# List TODOs across docs
grep -r "TODO\|FIXME" docs/
```

### Documentation Health
```bash
# Check document freshness
for f in docs/**/*.md; do 
  echo "$(stat -c %y $f | cut -d' ' -f1) - $f"
done | sort -r

# Find docs without parent link
grep -L "Parent:" docs/**/*.md
```

## Related Documents
- [ROOT_PROMPT.md](../../ROOT_PROMPT.md) - Project hub
- [coding-standards.md](coding-standards.md) - Code guidelines
- [contributing.md](contributing.md) - Contribution process
- `/docs/project/iterations/` - All iteration records

---
*Part of the [V7 Project](../../ROOT_PROMPT.md)*