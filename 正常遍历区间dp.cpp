#include<iostream>
#include<string>
const int N=1001;
int dp[N][N];
using namespace std;
int main()
{
	string s;
	cin>>s;
	int t=s.size();
	if(t==1)
	{
		cout<<'0';
		return 0;
	}
	for(int i=t-2;i>=0;i--)
	{
		for(int j=i+1;j<t;j++)
		{
			if(s[i]==s[j])
			{
				dp[i][j]=dp[i+1][j-1];
			}
			else
			{
				dp[i][j]=min(dp[i+1][j]+1,dp[i][j-1]+1);
			}
		}
	}
	cout<<dp[0][t-1];
	return 0;
}
