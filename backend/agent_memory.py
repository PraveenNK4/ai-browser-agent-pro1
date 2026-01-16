import json
import os
from datetime import datetime

class AgentMemory:
    def __init__(self, memory_file="agent_memory.json"):
        self.memory_file = memory_file
        self.memory = self.load_memory()
    
    def load_memory(self):
        """Load memory from file"""
        if os.path.exists(self.memory_file):
            try:
                with open(self.memory_file, 'r') as f:
                    return json.load(f)
            except:
                return {"tasks": [], "learned_selectors": {}, "common_patterns": []}
        return {"tasks": [], "learned_selectors": {}, "common_patterns": []}
    
    def save_memory(self):
        """Save memory to file"""
        with open(self.memory_file, 'w') as f:
            json.dump(self.memory, f, indent=2)
    
    def add_task(self, task_description, url, success, actions):
        """Record a completed task"""
        task_record = {
            "timestamp": datetime.now().isoformat(),
            "description": task_description,
            "url": url,
            "success": success,
            "actions": actions
        }
        self.memory["tasks"].append(task_record)
        # Keep only last 50 tasks
        if len(self.memory["tasks"]) > 50:
            self.memory["tasks"] = self.memory["tasks"][-50:]
        self.save_memory()
    
    def learn_selector(self, domain, element_type, selector):
        """Learn successful selectors for specific domains"""
        if domain not in self.memory["learned_selectors"]:
            self.memory["learned_selectors"][domain] = {}
        if element_type not in self.memory["learned_selectors"][domain]:
            self.memory["learned_selectors"][domain][element_type] = []
        
        if selector not in self.memory["learned_selectors"][domain][element_type]:
            self.memory["learned_selectors"][domain][element_type].append(selector)
        self.save_memory()
    
    def get_learned_selectors(self, domain, element_type):
        """Get previously successful selectors for a domain"""
        return self.memory["learned_selectors"].get(domain, {}).get(element_type, [])
    
    def get_similar_tasks(self, task_description, limit=3):
        """Find similar tasks from history"""
        # Simple keyword matching - could be improved with embeddings
        keywords = set(task_description.lower().split())
        similar = []
        
        for task in self.memory["tasks"]:
            task_keywords = set(task["description"].lower().split())
            overlap = len(keywords & task_keywords)
            if overlap > 0:
                similar.append((overlap, task))
        
        similar.sort(reverse=True, key=lambda x: x[0])
        return [task for _, task in similar[:limit]]
