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
	int i=0;
	int j=1;
	int j_init=1;
	while(1)
	{
		
		if(s[i]==s[j])
		{
			dp[i][j]=dp[i+1][j-1];
		}
		else
		{
			dp[i][j]=min(dp[i+1][j]+1,dp[i][j-1]+1);
		}
		if(i==0 && j==t-1)
		{
			break;
		}
		i++;
		j++;
		if(j==t)
		{
			j_init++;
			i=0;
			j=j_init;
		}
	}
	cout<<dp[0][t-1];
	return 0;
}
