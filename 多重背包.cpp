#include<iostream>
using namespace std;
int dp[101][101];
int main()
{
	int n,T;
	cin>>n>>T;
	int x[101];
	int w[101];
	int v[101];
	for(int i=1;i<=n;i++)
	{
		cin>>x[i]>>w[i]>>v[i];
	}
	for(int i=1;i<=n;i++)
	{
		for(int j=0;j<=T;j++)
		{
			dp[i][j]=dp[i-1][j];
			for(int k=1;k<=x[i];k++)
			{
				if(j-k*w[i]<0)
				{
					break;
				}
				if(dp[i][j]<dp[i-1][j-k*w[i]]+k*v[i])
				{
					dp[i][j]=dp[i-1][j-k*w[i]]+k*v[i];
				}
			}
		}
	}
	cout<<dp[n][T]<<endl;
	return 0;
}
