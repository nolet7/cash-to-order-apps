import json
p="eks-cluster-boundary.json"
b=json.load(open(p))
for st in b["Statement"]:
    if st.get("Sid")=="ElbServiceLinkedRole":
        st["Resource"]="arn:aws:iam::__ACCOUNT_ID__:role/aws-service-role/elasticloadbalancing.amazonaws.com/AWSServiceRoleForElasticLoadBalancing"
        st["Condition"]={"StringEquals":{"iam:AWSServiceName":"elasticloadbalancing.amazonaws.com"}}
    if st.get("Sid") in ("ElbServiceLinkedRole",):
        pass
json.dump(b,open(p,"w"),indent=2)
print("SLR statements:", [s["Sid"] for s in b["Statement"]])
