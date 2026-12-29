import json
b=json.load(open("eks-cluster-boundary.json"))
for st in b["Statement"]:
    if st.get("Sid")=="CreateProjectTagged":
        st["Action"]=[a for a in st["Action"] if not a.startswith("iam:")]
        print("CreateProjectTagged actions:", len(st["Action"]))
json.dump(b,open("eks-cluster-boundary.json","w"),indent=2)
