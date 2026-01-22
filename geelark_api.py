"""
GeeLark API Client - Based on Official API Documentation
Handles all GeeLark API interactions for the follower automation

This module provides:
- Phone list management
- Custom task creation (appears in GeeLark Logs tab)
- Task status querying
- Environment variable management for phones
"""
import os
import requests
from datetime import datetime
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


class TaskStatus:
    """Task status constants"""
    WAITING = 1
    IN_PROGRESS = 2
    COMPLETED = 3
    FAILED = 4
    CANCELLED = 7


class GeeLarkAPI:
    """
    GeeLark API Client
    
    Task Types:
        42 = Custom (Instagram, Facebook, YouTube, etc.)
    
    Task Statuses:
        1 = Waiting
        2 = In progress
        3 = Completed
        4 = Failed
        7 = Cancelled
    """
    
    STATUS_WAITING = 1
    STATUS_IN_PROGRESS = 2
    STATUS_COMPLETED = 3
    STATUS_FAILED = 4
    STATUS_CANCELLED = 7
    
    STATUS_NAMES = {
        1: "Waiting",
        2: "In progress", 
        3: "Completed",
        4: "Failed",
        7: "Cancelled"
    }

    def __init__(self, api_key: str, auth_token: str = None, app_id: str = None):
        """
        Initialize GeeLark API client
        
        Args:
            api_key: GeeLark API Key
            auth_token: GeeLark Bearer Token (can be same as api_key)
            app_id: GeeLark App ID (optional)
        """
        self.api_key = api_key
        self.auth_token = auth_token or api_key
        self.app_id = app_id
        self.base_url = os.getenv("GEELARK_API_URL", "https://openapi.geelark.com/open/v1")

    def _get_headers(self) -> Dict[str, str]:
        """Get authorization headers - uses AUTH_TOKEN for Bearer auth"""
        headers = {
            "Authorization": f"Bearer {self.auth_token}",
            "Content-Type": "application/json"
        }
        return headers

    def _make_request(self, endpoint: str, payload: Dict = None) -> Dict:
        """Make POST request to GeeLark API"""
        url = f"{self.base_url}{endpoint}"
        payload = payload or {}
        
        try:
            response = requests.post(
                url,
                headers=self._get_headers(),
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            
            if result.get("code") == 0:
                return {
                    "success": True, 
                    "data": result.get("data", {}),
                    "traceId": result.get("traceId")
                }
            else:
                logger.error(f"API error: {result.get('msg')} (code: {result.get('code')})")
                return {
                    "success": False, 
                    "error": result.get("msg", "Unknown error"),
                    "code": result.get("code")
                }
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {e}")
            return {"success": False, "error": str(e)}

    # =========================================================
    # Task Flow Query (to get flowId for creating tasks)
    # =========================================================
    
    def query_task_flows(self, page: int = 1, page_size: int = 50) -> Dict:
        """
        Query available task flows (Custom Flows)
        
        Use this to get the flowId needed for create_custom_task()
        
        Returns:
            Dict with flows list containing id, name, etc.
        """
        payload = {
            "page": page,
            "pageSize": page_size
        }
        
        result = self._make_request("/task/flow/query", payload)
        
        if result.get("success"):
            data = result.get("data", {})
            flows = data.get("items", data.get("list", []))
            total = data.get("total", len(flows))
            logger.info(f"Found {len(flows)} task flows")
            return {"success": True, "flows": flows, "total": total}
        
        return result
    
    def get_flow_id_by_name(self, flow_name: str) -> Optional[str]:
        """
        Get flowId by searching for flow name
        
        Args:
            flow_name: Name of the custom flow (partial match)
            
        Returns:
            flowId string or None if not found
        """
        result = self.query_task_flows(page_size=100)
        
        if not result.get("success"):
            return None
        
        flows = result.get("flows", [])
        target = flow_name.lower()
        
        for flow in flows:
            name = flow.get("name", "").lower()
            if target in name:
                flow_id = flow.get("id")
                logger.info(f"Found flow '{flow.get('name')}' with ID: {flow_id}")
                return flow_id
        
        logger.warning(f"No flow found matching '{flow_name}'")
        return None

    # =========================================================
    # Phone Management
    # =========================================================
    
    def get_phone_list(self, page: int = 1, page_size: int = 200) -> Dict:
        """
        Get list of cloud phones
        
        Returns:
            Dict with phones list, total count
        """
        payload = {
            "page": page,
            "pageSize": page_size
        }
        
        result = self._make_request("/phone/list", payload)
        
        if result.get("success"):
            data = result.get("data", {})
            phones = data.get("items", data.get("list", []))
            total = data.get("total", len(phones))
            logger.info(f"Fetched {len(phones)} phones (total: {total})")
            return {"success": True, "phones": phones, "total": total}
        
        return result

    def get_all_phones(self) -> List[Dict]:
        """
        Get all phones with pagination support
        
        Returns:
            List of all phones
        """
        all_phones = []
        page = 1
        page_size = 100
        
        while True:
            result = self.get_phone_list(page=page, page_size=page_size)
            
            if not result.get("success"):
                break
            
            phones = result.get("phones", [])
            all_phones.extend(phones)
            
            total = result.get("total", 0)
            if len(all_phones) >= total or len(phones) < page_size:
                break
            
            page += 1
        
        logger.info(f"Total phones fetched: {len(all_phones)}")
        return all_phones

    def get_phones_by_tag(self, tag_name: str) -> List[Dict]:
        """
        Get all phones with a specific tag
        
        Args:
            tag_name: Tag name (e.g., "States", "M2", "Ashley")
            
        Returns:
            List of phones with the tag
        """
        all_phones = self.get_all_phones()
        target = tag_name.lower().strip()
        
        filtered = []
        for phone in all_phones:
            # Check tags array
            tags = phone.get("tags") or []
            for tag in tags:
                tag_str = tag.get("name", "") if isinstance(tag, dict) else str(tag)
                if tag_str.lower().strip() == target:
                    filtered.append(phone)
                    break
            else:
                # Also check group name
                group = phone.get("group") or {}
                group_name = group.get("name", "")
                if group_name.lower().strip() == target:
                    filtered.append(phone)
        
        logger.info(f"Found {len(filtered)} phones with tag '{tag_name}'")
        return filtered

    # =========================================================
    # Environment Variables (for uploading usernames to envRandom)
    # =========================================================
    
    def set_phone_env_variable(self, phone_id: str, key: str, values: List[str]) -> Dict:
        """
        Set environment variable for a phone (used for envRandom usernames)
        
        Args:
            phone_id: Cloud phone ID
            key: Variable name (e.g., "username")
            values: List of values (e.g., ["user1", "user2", "user3"])
            
        Returns:
            Success/failure status
        """
        payload = {
            "envId": phone_id,
            "key": key,
            "values": values
        }
        
        result = self._make_request("/phone/env/set", payload)
        
        if result.get("success"):
            logger.info(f"Set env '{key}' with {len(values)} values for phone {phone_id}")
        else:
            logger.error(f"Failed to set env for phone {phone_id}: {result.get('error')}")
        
        return result

    def get_phone_env_variables(self, phone_id: str) -> Dict:
        """
        Get environment variables for a phone
        
        Args:
            phone_id: Cloud phone ID
            
        Returns:
            Dict with environment variables
        """
        payload = {
            "envId": phone_id
        }
        
        return self._make_request("/phone/env/get", payload)

    def update_phone_remark(self, phone_id: str, remark: str) -> Dict:
        """
        Update phone's remark field with usernames
        
        This is used for ${_ENV_REMARK_} variable in Custom Flows.
        The remark field can contain multiple usernames separated by newlines.
        
        API: POST /open/v1/phone/detail/update
        
        Args:
            phone_id: Cloud phone ID
            remark: Remark string (usernames separated by newlines)
            
        Returns:
            Success/failure status
        """
        payload = {
            "id": phone_id,
            "remark": remark
        }
        
        result = self._make_request("/phone/detail/update", payload)
        
        if result.get("success"):
            logger.info(f"Updated remark for phone {phone_id}")
        else:
            logger.error(f"Failed to update remark for phone {phone_id}: {result.get('error')}")
        
        return result

    def upload_usernames_to_phone(self, phone_id: str, usernames: List[str]) -> Dict:
        """
        Upload usernames to phone's remark field for ${_ENV_REMARK_} variable
        
        Args:
            phone_id: Cloud phone ID
            usernames: List of usernames to upload
            
        Returns:
            Success/failure status
        """
        # Join usernames with newlines for the remark field
        remark = "\n".join(usernames)
        return self.update_phone_remark(phone_id, remark)

    # =========================================================
    # Custom Task Creation via RPA API
    # Tasks appear in GeeLark's Automation > Logs tab
    # API: POST /open/v1/task/rpa/add
    # =========================================================
    
    def create_custom_task(
        self,
        phone_id: str,
        flow_id: str,
        schedule_at: int,
        name: str = None,
        remark: str = None,
        param_map: Dict = None
    ) -> Dict:
        """
        Create a custom automation task (RPA)
        
        This will appear in GeeLark's Automation > Logs tab with status "Waiting for..."
        
        API: POST /open/v1/task/rpa/add
        
        Args:
            phone_id: Cloud phone ID
            flow_id: Task flow ID (from Task flow query API)
            schedule_at: Unix timestamp for scheduled execution
            name: Task name (up to 128 chars, appears in logs)
            remark: Remarks (up to 200 chars)
            param_map: Task flow parameters (file types should be arrays)
            
        Returns:
            Dict with task_id if successful
        """
        payload = {
            "id": phone_id,
            "flowId": flow_id,
            "scheduleAt": schedule_at
        }
        
        if name:
            payload["name"] = name[:128]  # Max 128 chars
        if remark:
            payload["remark"] = remark[:200]  # Max 200 chars
        if param_map:
            payload["paramMap"] = param_map
        
        result = self._make_request("/task/rpa/add", payload)
        
        if result.get("success"):
            data = result.get("data", {})
            task_id = data.get("id") or data.get("taskId")
            scheduled_str = datetime.fromtimestamp(schedule_at).strftime('%Y-%m-%d %H:%M:%S')
            
            logger.info(f"Created task: {task_id}")
            logger.info(f"  Phone: {phone_id}")
            logger.info(f"  Scheduled: {scheduled_str}")
            
            return {"success": True, "task_id": task_id, "data": data}
        
        return result

    # =========================================================
    # Task Query (from official API docs: POST /open/v1/task/query)
    # =========================================================
    
    def query_tasks(self, task_ids: List[str]) -> Dict:
        """
        Query task status by IDs
        
        API: POST /open/v1/task/query
        
        Args:
            task_ids: Array of task IDs (up to 100)
            
        Returns:
            Dict with tasks list including status, failCode, failDesc
        """
        if not task_ids:
            return {"success": False, "error": "No task IDs provided", "tasks": []}
        
        if len(task_ids) > 100:
            task_ids = task_ids[:100]
            logger.warning("Truncated to 100 task IDs")
        
        payload = {
            "ids": task_ids
        }
        
        result = self._make_request("/task/query", payload)
        
        if result.get("success"):
            data = result.get("data", {})
            total = data.get("total", 0)
            items = data.get("items", [])
            
            # Add status names
            for item in items:
                status = item.get("status")
                item["statusName"] = self.STATUS_NAMES.get(status, "Unknown")
            
            logger.info(f"Queried {len(items)} tasks")
            return {"success": True, "total": total, "tasks": items}
        
        return result

    def get_task_status(self, task_id: str) -> Dict:
        """
        Get single task status
        
        Args:
            task_id: Task ID
            
        Returns:
            Task details with status
        """
        result = self.query_tasks([task_id])
        
        if result.get("success"):
            tasks = result.get("tasks", [])
            if tasks:
                return {"success": True, "task": tasks[0]}
            return {"success": False, "error": "Task not found"}
        
        return result

    def cancel_task(self, task_id: str) -> Dict:
        """
        Cancel a scheduled task
        
        Args:
            task_id: Task ID to cancel
            
        Returns:
            Success/failure status
        """
        payload = {
            "id": task_id
        }
        
        result = self._make_request("/task/cancel", payload)
        
        if result.get("success"):
            logger.info(f"Cancelled task: {task_id}")
        else:
            logger.error(f"Failed to cancel task {task_id}: {result.get('error')}")
        
        return result

    # =========================================================
    # Utility Methods
    # =========================================================
    
    def print_tasks_table(self, tasks: List[Dict]):
        """Print formatted task table"""
        if not tasks:
            print("No tasks found")
            return
        
        print(f"\n{'='*90}")
        print(f"{'ID':<22} {'Phone':<15} {'Status':<12} {'Scheduled':<20} {'Plan':<20}")
        print(f"{'='*90}")
        
        for task in tasks:
            task_id = str(task.get("id", "N/A"))[:20]
            phone = str(task.get("serialName", "N/A"))[:13]
            status = task.get("statusName", "Unknown")
            
            schedule_at = task.get("scheduleAt", 0)
            scheduled = datetime.fromtimestamp(schedule_at).strftime('%Y-%m-%d %H:%M') if schedule_at else "N/A"
            
            plan = str(task.get("planName", "N/A"))[:18]
            
            # Status icon
            status_code = task.get("status")
            icon = "⏳" if status_code == 1 else \
                   "🔄" if status_code == 2 else \
                   "✅" if status_code == 3 else \
                   "❌" if status_code == 4 else \
                   "🚫" if status_code == 7 else "❓"
            
            print(f"{task_id:<22} {phone:<15} {icon} {status:<10} {scheduled:<20} {plan:<20}")
            
            # Print failure reason if failed
            if status_code == 4:
                fail_code = task.get("failCode", "N/A")
                fail_desc = task.get("failDesc", "Unknown error")
                print(f"    └─ Error {fail_code}: {fail_desc}")
        
        print(f"{'='*90}\n")
