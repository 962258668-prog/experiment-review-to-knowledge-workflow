# 数据模型

## SkillProfile

```json
{
  "skill_name": "",
  "display_name": "",
  "purpose": "",
  "target_users": [],
  "typical_requests": [],
  "negative_examples": [],
  "supported_inputs": [],
  "expected_outputs": [],
  "supported_workflows": [],
  "out_of_scope": [],
  "high_risk_actions": [],
  "required_confirmations": [],
  "target_location": "",
  "assumptions": []
}
```

## RunObservation

```json
{
  "observation_id": "",
  "target_skill": "",
  "skill_version": "",
  "task_summary": "",
  "input_types": [],
  "expected_result": "",
  "actual_result": "",
  "successful_behaviors": [],
  "missed_cases": [],
  "ambiguous_rules": [],
  "manual_corrections": [],
  "repeated_operations": [],
  "unnecessary_context": [],
  "validation_failures": [],
  "user_feedback": []
}
```

## ChangeProposal

```json
{
  "proposal_id": "",
  "target_skill": "",
  "target_version": "",
  "source_observations": [],
  "changes": [
    {
      "candidate_id": "",
      "problem": "",
      "evidence": [],
      "root_cause": "",
      "generalizability": "high|medium|low",
      "proposed_location": "skill|reference|script|asset|test|no_change",
      "proposed_change": "",
      "expected_benefit": "",
      "possible_side_effects": [],
      "validation_method": "",
      "status": "proposed|approved|rejected|implemented|validated"
    }
  ],
  "approved_by_user": false,
  "diff_confirmed_by_user": false,
  "validation": {
    "structure_ready": false,
    "new_behavior_ready": false,
    "regression_ready": false,
    "negative_case_ready": false,
    "release_ready": false
  }
}
```

运行记录默认保存在目标 Skill 外部。目标 Skill 内只保留其运行真正需要的资源。
