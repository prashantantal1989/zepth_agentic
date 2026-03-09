# Agent Test — Run Commands

All commands run from: `/var/www/html/Document_AI`

---

## Run all agents

```bash
python3 -m backend.tests.agent_test_runner --agent all --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

## Run a single agent

```bash
python3 -m backend.tests.agent_test_runner --agent <agent_id> --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

---

## Individual Agent Commands (copy-paste ready)

### 1. Document Register

```bash
python3 -m backend.tests.agent_test_runner --agent doc_register --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 2. RFI

```bash
python3 -m backend.tests.agent_test_runner --agent rfi --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 3. Submittal

```bash
python3 -m backend.tests.agent_test_runner --agent submittal --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 4. Authority Approval

```bash
python3 -m backend.tests.agent_test_runner --agent authority_approval --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 5. Risk Module

```bash
python3 -m backend.tests.agent_test_runner --agent risk_module --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 6. Mail

```bash
python3 -m backend.tests.agent_test_runner --agent mail --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 7. Transmittal

```bash
python3 -m backend.tests.agent_test_runner --agent transmittal --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 8. Dubai Building Code

```bash
python3 -m backend.tests.agent_test_runner --agent dubai_building_code --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 9. FIDIC Contract

```bash
python3 -m backend.tests.agent_test_runner --agent fidic_contract --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 10. Green Building

```bash
python3 -m backend.tests.agent_test_runner --agent green_building --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

### 11. OSH Code

```bash
python3 -m backend.tests.agent_test_runner --agent osh_code --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

---

## After running, regenerate result markdown files

```bash
python3 test_agent/generate_agent_results.py
```
